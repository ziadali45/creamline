"""Table-driven CLI dispatcher with lazy per-group parser builds.

Usage: ``creamline [--db PATH] [--actor NAME] [--json]
[--api-token TOKEN] <group> <command> ...``. Only the requested
group's parser is built, so help and dispatch stay fast as the
command surface grows into the thousands. Exit codes: 0 answered,
1 negative/partial answer, 2 unusable input or environment.
"""

from __future__ import annotations

import argparse
import os
import sys

from creamline import __version__
from creamline.access import record_token_use, require_category, resolve_actor
from creamline.cli_generic import (
    ACTION_CATEGORIES,
    ACTIONS,
    QuietParser,
    build_entity_parser,
    cli_name,
    run_entity,
)
from creamline.commands import Command, Context, convert_arg, in_group, load_commands
from creamline.declarations import Value
from creamline.errors import CreamlineError, ValidationError
from creamline.observability import capture_error, log, observe_command, record_mutation
from creamline.registry import load_all
from creamline.render import render_json, render_rows, render_value
from creamline.store import Store

GLOBAL_FLAGS = ("--db", "--actor", "--api-token")


def _split_globals(argv: list[str]) -> tuple[dict[str, str], list[str]]:
    """Pull leading global flags off; the rest is group + command."""
    globals_: dict[str, str] = {"json": ""}
    rest = list(argv)
    while rest:
        head = rest[0]
        if head == "--json":
            globals_["json"] = "1"
            rest.pop(0)
        elif head in GLOBAL_FLAGS:
            if len(rest) < 2:
                raise ValidationError("missing_argument", f"{head} needs a value")
            globals_[head[2:].replace("-", "_")] = rest[1]
            rest = rest[2:]
        elif head in ("--help", "-h"):
            globals_["help"] = "1"
            rest.pop(0)
        elif head == "--version":
            globals_["version"] = "1"
            rest.pop(0)
        else:
            break
    return globals_, rest


def _top_help(groups: dict[str, str]) -> str:
    lines = [
        f"creamline {__version__} — dairy creamery and cheese production operations",
        "",
        "usage: creamline [--db PATH] [--actor NAME] [--json] [--api-token TOKEN]",
        "                 <group> <command> [arguments]",
        "",
        "groups:",
    ]
    for name in sorted(groups):
        lines.append(f"  {name:<14} {groups[name]}")
    lines += [
        "",
        "environment: CREAMLINE_DB, CREAMLINE_ACTOR, CREAMLINE_STRICT_ACTORS,",
        "  CREAMLINE_REQUIRE_CREDENTIAL, CREAMLINE_ACTOR_PASSWORD,",
        "  CREAMLINE_API_TOKEN, CREAMLINE_CREDENTIAL_POLICY, CREAMLINE_LOG",
    ]
    return "\n".join(lines)


def _group_help(store: Store, group: str) -> str:
    lines = [f"creamline {group} — {store.registry.groups[group]}", "", "entities:"]
    for entity in store.registry.in_group(group):
        lines.append(f"  {cli_name(entity.name):<24} {'|'.join(ACTIONS)}")
    specials = in_group(group)
    if specials:
        lines.append("")
        lines.append("commands:")
        for item in specials:
            lines.append(f"  {item.name:<24} {item.summary} [{item.category}]")
    return "\n".join(lines)


def _special_parser(command: Command) -> argparse.ArgumentParser:
    parser = QuietParser(
        prog=f"creamline {command.group} {command.name}", description=command.summary
    )
    for arg in command.args:
        if arg.positional:
            parser.add_argument(
                arg.name,
                nargs=None if arg.required else "?",
                default=None,
                help=arg.help,
                choices=list(arg.choices) or None,
            )
        elif arg.kind == "flag":
            parser.add_argument(f"--{arg.name}", action="store_true", default=False, help=arg.help)
        else:
            parser.add_argument(
                f"--{arg.name}",
                default=None,
                required=arg.required,
                help=arg.help,
                choices=list(arg.choices) or None,
            )
    return parser


def _special_values(command: Command, args: argparse.Namespace) -> dict[str, Value]:
    values: dict[str, Value] = {}
    for arg in command.args:
        raw = getattr(args, arg.name.replace("-", "_"), None)
        if arg.kind == "flag":
            values[arg.name] = 1 if raw else 0
        else:
            values[arg.name] = convert_arg(arg, raw)
    return values


def _emit(result: object, json_output: bool) -> None:
    if json_output:
        print(render_json(result))
        return
    if isinstance(result, dict) and "records" in result and "total" in result:
        records = result["records"]
        if isinstance(records, list):
            print(render_rows(records, int(str(result["total"]))))
            return
    print(render_value(result))


def _dispatch(store: Store, ctx: Context, group: str, rest: list[str]) -> tuple[object, int]:
    if not rest or rest[0] in ("--help", "-h"):
        return _group_help(store, group), 0
    head = rest[0]
    specials = {item.name: item for item in in_group(group)}
    if head in specials:
        command = specials[head]
        require_category(ctx.actor, command.category)
        record_token_use(store, ctx.actor)
        args = _special_parser(command).parse_args(rest[1:])
        result = command.handler(ctx, _special_values(command, args))
        if isinstance(result, tuple):
            return result
        return result, 0
    entities = {cli_name(entity.name): entity for entity in store.registry.in_group(group)}
    if head in entities:
        entity = entities[head]
        if len(rest) < 2 or rest[1] in ("--help", "-h"):
            build_entity_parser(entity).print_help()
            return "", 0
        action = rest[1]
        if action not in ACTIONS:
            raise ValidationError(
                "unknown_action",
                f"{head} action must be one of {', '.join(ACTIONS)}, got {action!r}",
            )
        require_category(ctx.actor, ACTION_CATEGORIES[action])
        record_token_use(store, ctx.actor)
        args = build_entity_parser(entity).parse_args(rest[1:])
        result, status = run_entity(ctx, entity, action, args)
        if action in ("add", "update", "transition"):
            record_mutation(entity.name, action)
        return result, status
    known = sorted([*specials, *entities])
    raise ValidationError(
        "unknown_command", f"{group} has no command {head!r}; known: {', '.join(known)}"
    )


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    json_output = "--json" in raw_argv
    group = ""
    command_name = ""
    try:
        globals_, rest = _split_globals(raw_argv)
        json_output = bool(globals_.get("json"))
        if globals_.get("version"):
            print(f"creamline {__version__}")
            return 0
        registry = load_all()
        load_commands()
        if globals_.get("help") or not rest:
            print(_top_help(registry.groups))
            return 0
        group = rest[0]
        command_name = rest[1] if len(rest) > 1 else ""
        if group not in registry.groups:
            raise ValidationError(
                "unknown_group",
                f"unknown group {group!r}; known: {', '.join(sorted(registry.groups))}",
            )
        db_path = globals_.get("db") or os.environ.get("CREAMLINE_DB", "creamline.db")
        strict = os.environ.get("CREAMLINE_STRICT_ACTORS") == "1"
        require_credential = os.environ.get("CREAMLINE_REQUIRE_CREDENTIAL") == "1"
        policy = os.environ.get("CREAMLINE_CREDENTIAL_POLICY", "")
        actor_name = globals_.get("actor") or os.environ.get("CREAMLINE_ACTOR", "owner")
        token = globals_.get("api_token") or os.environ.get("CREAMLINE_API_TOKEN") or None
        password = os.environ.get("CREAMLINE_ACTOR_PASSWORD") or None
        with Store(db_path, registry) as store:
            actor = resolve_actor(
                store,
                actor_name,
                strict_actors=strict,
                require_credential=require_credential,
                password=password,
                token=token,
            )
            ctx = Context(
                store=store,
                actor=actor,
                json_output=json_output,
                strict_actors=strict,
                require_credential=require_credential,
                credential_policy=policy,
            )
            with observe_command(group, command_name) as outcome:
                try:
                    result, status = _dispatch(store, ctx, group, rest[1:])
                except CreamlineError:
                    outcome["outcome"] = "error"
                    raise
                outcome["outcome"] = "ok" if status == 0 else "negative"
            if result != "":
                _emit(result, json_output)
            return status
    except CreamlineError as exc:
        if json_output:
            print(render_json(exc.as_dict()))
        else:
            print(f"error [{exc.code}]: {exc.message}", file=sys.stderr)
        log().warning("command_error", group=group, command=command_name, code=exc.code)
        return exc.exit_status
    except BrokenPipeError:
        return 0
    except Exception as exc:  # unhandled: capture, report, exit 2
        capture_error(exc, group, command_name, "internal_error")
        log().error("internal_error", group=group, command=command_name, error=str(exc))
        if os.environ.get("CREAMLINE_DEBUG") == "1":
            raise
        message = {"error": "internal_error", "message": "unexpected internal error"}
        print(
            render_json(message)
            if json_output
            else "error [internal_error]: unexpected internal error",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
