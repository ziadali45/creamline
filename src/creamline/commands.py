"""Command registry: special commands declared as table rows.

Generic entity commands (add/list/show/update/transition/count/
export-csv) are generated from declarations by the dispatcher.
Anything with real operational logic — summaries, acceptances,
fulfilment, verification — registers here as one row: group, name,
permission category, summary, argument spec, handler. Handlers are
thin: parse, call domain, return data. The command reference is
generated from this same table and pinned by tests.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from creamline.access import Actor
from creamline.declarations import Value
from creamline.errors import ValidationError
from creamline.store_api import Store
from creamline.units import parse_cents, parse_date, parse_int


@dataclass
class Context:
    store: Store
    actor: Actor
    json_output: bool = False
    strict_actors: bool = False
    require_credential: bool = False
    credential_policy: str = ""


# Handler returns (result, exit_status) or just a result for exit 0.
Handler = Callable[[Context, dict[str, Value]], object]


@dataclass(frozen=True)
class Arg:
    name: str
    kind: str = "text"  # text | int | cents | flag | date
    required: bool = False
    default: Value = None
    help: str = ""
    choices: tuple[str, ...] = ()
    positional: bool = False


@dataclass(frozen=True)
class Command:
    group: str
    name: str
    category: str  # read | write | admin
    summary: str
    handler: Handler
    args: tuple[Arg, ...] = field(default_factory=tuple)


# Argument shapes repeated across areas have one home here, so help
# text and defaults cannot drift between commands.
ON_ARG = Arg("on", help="date YYYY-MM-DD, default today")
PERIOD_ARG = Arg("period", positional=True, required=True, help="period as YYYY-MM")


def code_arg(name: str, help: str = "") -> Arg:
    """A required positional record-code argument.

    Most special commands take one record code positionally;
    the shape is stated once here instead of repeating
    positional/required/help at every command row.
    """
    return Arg(name, positional=True, required=True, help=help or f"{name} code")


def within_days_arg(default: int) -> Arg:
    return Arg("within-days", "int", default=default, help="horizon in days")


def date_value(args: dict[str, Value], name: str = "on") -> date:
    """Optional --on/--issued-on style argument, defaulting to today."""
    raw = args.get(name)
    return parse_date(str(raw), name) if raw else date.today()


def within_days_value(args: dict[str, Value], default: int) -> int:
    raw = args.get("within-days")
    return int(raw) if raw is not None else default


COMMANDS: list[Command] = []
_BY_KEY: dict[tuple[str, str], Command] = {}


def register(command: Command) -> Command:
    key = (command.group, command.name)
    if key in _BY_KEY:
        raise ValueError(f"command {command.group} {command.name} already registered")
    if command.category not in ("read", "write", "admin"):
        raise ValueError(f"command {key} has unknown category {command.category!r}")
    COMMANDS.append(command)
    _BY_KEY[key] = command
    return command


def command(
    group: str, name: str, category: str, summary: str, args: tuple[Arg, ...] = ()
) -> Callable[[Handler], Handler]:
    def decorator(handler: Handler) -> Handler:
        register(Command(group, name, category, summary, handler, args))
        return handler

    return decorator


def read_command(
    group: str, name: str, summary: str, args: tuple[Arg, ...] = ()
) -> Callable[[Handler], Handler]:
    """Register a read-category command; category stated once, here."""
    return command(group, name, "read", summary, args)


def summary_command(
    group: str, summary: str, fn: Callable[..., dict[str, object]], *, dated: bool = False
) -> Handler:
    """Register an area's read-only summary command in one row.

    Every area summary is the same shape — call the domain summary
    with the store, and with today when it is date-sensitive — so
    the shape lives here and area modules state only their row.
    """

    def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
        return fn(ctx.store, date.today()) if dated else fn(ctx.store)

    read_command(group, "summary", summary)(handler)
    return handler


def report_command(
    group: str, name: str, summary: str, fn: Callable[[Store], dict[str, object]]
) -> Handler:
    """Register a read report over the store in one row.

    Thin handlers that only delegate to a domain report are table
    rows, not functions: the delegation shape lives here once and
    each area states group, name, summary, and report function.
    """

    def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
        return fn(ctx.store)

    read_command(group, name, summary)(handler)
    return handler


def dated_command(
    group: str, name: str, summary: str, fn: Callable[[Store, date], dict[str, object]]
) -> Handler:
    """Register a read report as of today in one row."""

    def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
        return fn(ctx.store, date.today())

    read_command(group, name, summary)(handler)
    return handler


def on_command(
    group: str, name: str, summary: str, fn: Callable[[Store, date], dict[str, object]]
) -> Handler:
    """Register a read report with an --on date argument in one row."""

    def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
        return fn(ctx.store, date_value(args))

    read_command(group, name, summary, args=(ON_ARG,))(handler)
    return handler


def period_command(
    group: str, name: str, summary: str, fn: Callable[[Store, str], dict[str, object]]
) -> Handler:
    """Register a read report over a YYYY-MM period argument in one row."""

    def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
        return fn(ctx.store, str(args["period"]))

    read_command(group, name, summary, args=(PERIOD_ARG,))(handler)
    return handler


def _code_command(
    group: str,
    name: str,
    summary: str,
    arg: str,
    fn: Callable[[Store, str], dict[str, object]],
    *,
    help: str,
    optional: bool,
) -> Handler:
    """Shared registrar for record-code report rows, required or filter."""

    def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
        return fn(ctx.store, str(args[arg] or ""))

    arg_spec = Arg(arg, help=help) if optional else code_arg(arg, help)
    read_command(group, name, summary, args=(arg_spec,))(handler)
    return handler


def code_command(
    group: str,
    name: str,
    summary: str,
    arg: str,
    fn: Callable[[Store, str], dict[str, object]],
    *,
    help: str = "",
) -> Handler:
    """Register a read report over one record code argument in one row."""
    return _code_command(group, name, summary, arg, fn, help=help, optional=False)


def optional_code_command(
    group: str,
    name: str,
    summary: str,
    arg: str,
    fn: Callable[[Store, str], dict[str, object]],
    *,
    help: str = "",
) -> Handler:
    """Register a read report with an optional --<arg> filter in one row.

    The domain function receives the filter code or an empty string
    for unscoped, so optional scoping has one shape across areas.
    """
    return _code_command(group, name, summary, arg, fn, help=help, optional=True)


def window_command(
    group: str,
    name: str,
    summary: str,
    key: str,
    fn: Callable[..., list[dict[str, object]]],
    *,
    default_days: int,
    totals: Callable[[list[dict[str, object]]], dict[str, object]] | None = None,
) -> Handler:
    """Register a read report over a --within-days window in one row.

    The domain function takes (store, today, days) and returns rows;
    the envelope is always within_days, the named rows, and count,
    plus any totals the area derives from its rows.
    """

    def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
        days = within_days_value(args, default_days)
        rows = fn(ctx.store, date.today(), days)
        result: dict[str, object] = {
            "within_days": days,
            key: rows,
            "count": len(rows),
        }
        if totals is not None:
            result.update(totals(rows))
        return result

    read_command(group, name, summary, args=(within_days_arg(default_days),))(handler)
    return handler


def write_command(
    group: str, name: str, summary: str, args: tuple[Arg, ...] = ()
) -> Callable[[Handler], Handler]:
    """Register a write-category command; category stated once, here."""
    return command(group, name, "write", summary, args)


def admin_command(
    group: str, name: str, summary: str, args: tuple[Arg, ...] = ()
) -> Callable[[Handler], Handler]:
    """Register an admin-category command; category stated once, here."""
    return command(group, name, "admin", summary, args)


def in_group(group: str) -> list[Command]:
    return [item for item in COMMANDS if item.group == group]


def convert_arg(arg: Arg, raw: str | None) -> Value:
    """Convert one CLI string to the declared kind, refusing junk."""
    if raw is None:
        if arg.required:
            raise ValidationError("missing_argument", f"--{arg.name} is required")
        return arg.default
    if arg.kind == "int":
        return parse_int(raw, arg.name)
    if arg.kind == "cents":
        return parse_cents(raw, arg.name)
    if arg.choices and raw not in arg.choices:
        raise ValidationError(
            "invalid_choice", f"--{arg.name} must be one of {', '.join(arg.choices)}"
        )
    return raw


COMMAND_MODULES: tuple[str, ...] = (
    "commands_system",
    "commands_access",
    "commands_suppliers",
    "commands_intake",
    "commands_storage",
    "commands_vats",
    "commands_moulding",
    "commands_aging",
    "commands_grading",
    "commands_packaging",
    "commands_sales",
    "commands_safety",
    "commands_operations",
    "commands_dairy",
    "commands_distribution",
    "commands_market",
    "commands_procurement",
    "commands_compliance",
    "commands_environment",
    "commands_visitors",
    "commands_workforce",
    "commands_finance",
    "commands_quality",
    "commands_recipes",
    "commands_planning",
    "commands_workshop",
    "commands_commercial",
    "commands_retail",
)

_loaded = False


def load_commands() -> list[Command]:
    global _loaded
    if not _loaded:
        import importlib

        for module in COMMAND_MODULES:
            importlib.import_module(f"creamline.{module}")
        _loaded = True
    return COMMANDS


def leaf_count(entity_count: int) -> int:
    """Generic entity commands (7 each) plus registered specials."""
    return entity_count * 7 + len(load_commands())
