"""Generic entity commands generated from declarations.

Every entity gets add/list/show/update/transition/count/export-csv
with field flags derived from its spec, so an area's CLI surface is
its declaration plus its special commands — never a hand-copied
parser per entity. Categories: reads are ``read``, mutations are
``write``; the dispatcher enforces them before handlers run.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import NoReturn

from creamline.commands import Context
from creamline.declarations import Entity, Field, Value
from creamline.errors import ValidationError
from creamline.interchange import export_csv
from creamline.units import parse_cents, parse_int
from creamline.validation import mask_secrets

ACTIONS = ("add", "list", "show", "update", "transition", "count", "export-csv")
ACTION_CATEGORIES = {
    "add": "write",
    "list": "read",
    "show": "read",
    "update": "write",
    "transition": "write",
    "count": "read",
    "export-csv": "read",
}
_INT_KINDS = frozenset({"int", "ml", "grams", "bp", "mdeg", "count"})


class QuietParser(argparse.ArgumentParser):
    """Argument parser that refuses through the typed error contract.

    Stock argparse prints usage and raises SystemExit, bypassing
    the exit-code and JSON error envelope every other refusal
    uses. Raising ValidationError keeps unusable input at exit 2
    with a stable code, in text and JSON modes alike.
    """

    def error(self, message: str) -> NoReturn:
        raise ValidationError("invalid_arguments", message)


def cli_name(entity_name: str) -> str:
    return entity_name.replace("_", "-")


def flag_name(field_name: str) -> str:
    return "--" + field_name.replace("_", "-")


def _add_field_flags(parser: argparse.ArgumentParser, entity: Entity) -> None:
    for item in entity.fields:
        if item.secret:
            continue
        help_text = item.help or item.kind
        if not item.help and item.kind == "ref":
            help_text = f"code of {item.ref}"
        if not item.help and item.choices:
            help_text = "one of " + ", ".join(item.choices)
        parser.add_argument(
            flag_name(item.name),
            dest=item.name,
            default=None,
            metavar=item.kind.upper(),
            help=help_text + (" (required)" if item.required else ""),
        )


def build_entity_parser(entity: Entity) -> argparse.ArgumentParser:
    parser = QuietParser(
        prog=f"creamline {entity.group} {cli_name(entity.name)}",
        description=entity.summary or f"{entity.name} records",
    )
    actions = parser.add_subparsers(dest="action", required=True)

    add = actions.add_parser("add", help=f"create a {entity.name}")
    add.add_argument("--code", required=True, help="stable human code")
    _add_field_flags(add, entity)

    listing = actions.add_parser("list", help=f"list {entity.name} records")
    listing.add_argument("--status", default=None)
    listing.add_argument("--search", default="")
    listing.add_argument("--limit", type=int, default=100)
    listing.add_argument("--offset", type=int, default=0)
    listing.add_argument("--order-by", default="code")
    listing.add_argument(
        "--filter",
        action="append",
        default=[],
        metavar="FIELD=VALUE",
        help="exact-match filter, repeatable",
    )

    show = actions.add_parser("show", help=f"show one {entity.name}")
    show.add_argument("code")

    update = actions.add_parser("update", help=f"update a {entity.name}")
    update.add_argument("code")
    update.add_argument(
        "--version", type=int, default=None, help="expected version for optimistic locking"
    )
    update.add_argument(
        "--clear",
        action="append",
        default=[],
        metavar="FIELD",
        help="clear a field to empty, repeatable",
    )
    _add_field_flags(update, entity)

    transition = actions.add_parser("transition", help="move lifecycle state")
    transition.add_argument("code")
    transition.add_argument("target", choices=list(entity.states))

    actions.add_parser("count", help="counts by status")

    export = actions.add_parser("export-csv", help="write records as CSV")
    export.add_argument("path")
    return parser


def _convert(item: Field, raw: str) -> Value:
    if item.kind in _INT_KINDS:
        return parse_int(raw, item.name)
    if item.kind == "cents":
        return parse_cents(raw, item.name)
    if item.kind == "bool":
        lowered = raw.strip().lower()
        if lowered in ("1", "true", "yes"):
            return 1
        if lowered in ("0", "false", "no"):
            return 0
        raise ValidationError("invalid_bool", f"--{item.name} must be true or false, got {raw!r}")
    return raw


def _field_values(entity: Entity, args: argparse.Namespace) -> dict[str, Value]:
    values: dict[str, Value] = {}
    for item in entity.fields:
        if item.secret:
            continue
        raw = getattr(args, item.name, None)
        if raw is not None:
            values[item.name] = _convert(item, str(raw))
    return values


def _filters(entity: Entity, pairs: list[str], status: str | None) -> dict[str, Value]:
    filters: dict[str, Value] = {}
    if status:
        filters["status"] = status
    for pair in pairs:
        if "=" not in pair:
            raise ValidationError("invalid_filter", f"filter {pair!r} must look like FIELD=VALUE")
        name, raw = pair.split("=", 1)
        item = entity.field_named(name)
        if item is None and name not in ("code", "status"):
            raise ValidationError(
                "unknown_field", f"{entity.name} has no field {name!r} to filter by"
            )
        filters[name] = _convert(item, raw) if item is not None else raw
    return filters


def run_entity(
    ctx: Context, entity: Entity, action: str, args: argparse.Namespace
) -> tuple[object, int]:
    store = ctx.store
    actor = ctx.actor.name
    if action == "add":
        record = store.create(entity.name, args.code, _field_values(entity, args), actor)
        return mask_secrets(entity, record), 0
    if action == "list":
        rows, total = store.list_records(
            entity.name,
            _filters(entity, args.filter, args.status),
            search=args.search,
            limit=args.limit,
            offset=args.offset,
            order_by=args.order_by.replace("-", "_"),
        )
        masked = [mask_secrets(entity, row) for row in rows]
        return {"records": masked, "total": total, "shown": len(masked)}, 0
    if action == "show":
        return mask_secrets(entity, store.get(entity.name, args.code)), 0
    if action == "update":
        values = _field_values(entity, args)
        for name in args.clear:
            if entity.field_named(name) is None:
                raise ValidationError(
                    "unknown_field", f"{entity.name} has no field {name!r} to clear"
                )
            values[name] = None
        record = store.update(entity.name, args.code, values, actor, expected_version=args.version)
        return mask_secrets(entity, record), 0
    if action == "transition":
        record = store.transition(entity.name, args.code, args.target, actor)
        return mask_secrets(entity, record), 0
    if action == "count":
        counts = store.count_by_status(entity.name)
        return {"entity": entity.name, "total": sum(counts.values()), "by_status": counts}, 0
    if action == "export-csv":
        text = export_csv(store, entity.name)
        Path(args.path).write_text(text, encoding="utf-8")
        row_count = max(0, text.count("\n") - 1)
        return {"path": args.path, "rows": row_count}, 0
    raise ValidationError("unknown_action", f"unknown action {action!r}")
