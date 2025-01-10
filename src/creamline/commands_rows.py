"""Table-row registrars for thin report commands.

Each registrar takes group, name, summary, and a domain function and
registers one read command, so areas declare reports as rows instead
of repeating handler boilerplate. The core registry (Command, Arg,
read/write/admin registration, dispatch helpers) lives in commands.py.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from creamline.commands import (
    ON_ARG,
    PERIOD_ARG,
    Arg,
    Context,
    Handler,
    code_arg,
    date_value,
    read_command,
    within_days_arg,
    within_days_value,
)
from creamline.declarations import Value
from creamline.store_api import Store

# One report over one record code (or filter): the registrar rows
# below state group/name/summary/arg and this shape.
CodeReport = Callable[[Store, str], dict[str, object]]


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
    fn: CodeReport,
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
    fn: CodeReport,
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
    fn: CodeReport,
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
