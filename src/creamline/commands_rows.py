"""Area-bound registrars for thin report commands.

An area module binds its command group once —
``safety = area_commands("safety")`` — then declares each report as
one row: ``safety.period("monitoring-compliance", "...", fn)``. The
delegation shapes (store only, as of today, --on date, YYYY-MM
period, one record code, --within-days window) live here once, so
area modules state only name, summary, and domain function. The
core registry (Command, Arg, read/write/admin registration,
dispatch helpers) lives in commands.py.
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
# below state name/summary/arg and this shape.
CodeReport = Callable[[Store, str], dict[str, object]]
StoreReport = Callable[[Store], dict[str, object]]
DatedReport = Callable[[Store, date], dict[str, object]]
PeriodReport = Callable[[Store, str], dict[str, object]]
WindowReport = Callable[..., list[dict[str, object]]]


class AreaCommands:
    """Report-command registrars bound to one command group."""

    def __init__(self, group: str) -> None:
        self.group = group

    def summary(
        self, summary: str, fn: Callable[..., dict[str, object]], *, dated: bool = False
    ) -> Handler:
        """Register the area's read-only summary command in one row.

        Every area summary is the same shape — call the domain
        summary with the store, and with today when it is
        date-sensitive — so the shape lives here and area modules
        state only their row.
        """

        def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
            return fn(ctx.store, date.today()) if dated else fn(ctx.store)

        read_command(self.group, "summary", summary)(handler)
        return handler

    def report(self, name: str, summary: str, fn: StoreReport) -> Handler:
        """Register a read report over the store in one row."""

        def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
            return fn(ctx.store)

        read_command(self.group, name, summary)(handler)
        return handler

    def dated(self, name: str, summary: str, fn: DatedReport) -> Handler:
        """Register a read report as of today in one row."""

        def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
            return fn(ctx.store, date.today())

        read_command(self.group, name, summary)(handler)
        return handler

    def on(self, name: str, summary: str, fn: DatedReport) -> Handler:
        """Register a read report with an --on date argument in one row."""

        def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
            return fn(ctx.store, date_value(args))

        read_command(self.group, name, summary, args=(ON_ARG,))(handler)
        return handler

    def period(self, name: str, summary: str, fn: PeriodReport) -> Handler:
        """Register a read report over a YYYY-MM period argument in one row."""

        def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
            return fn(ctx.store, str(args["period"]))

        read_command(self.group, name, summary, args=(PERIOD_ARG,))(handler)
        return handler

    def code(
        self,
        name: str,
        summary: str,
        arg: str,
        fn: CodeReport,
        *,
        help: str = "",
        optional: bool = False,
    ) -> Handler:
        """Register a read report over one record code argument in one row.

        With ``optional`` the code is a filter instead of a
        requirement and the domain function receives an empty
        string when unscoped, so optional scoping has one shape
        across areas.
        """

        def handler(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
            return fn(ctx.store, str(args[arg] or ""))

        arg_spec = Arg(arg, help=help) if optional else code_arg(arg, help)
        read_command(self.group, name, summary, args=(arg_spec,))(handler)
        return handler

    def window(
        self,
        name: str,
        summary: str,
        key: str,
        fn: WindowReport,
        *,
        default_days: int,
        totals: Callable[[list[dict[str, object]]], dict[str, object]] | None = None,
    ) -> Handler:
        """Register a read report over a --within-days window in one row.

        The domain function takes (store, today, days) and returns
        rows; the envelope is always within_days, the named rows,
        and count, plus any totals the area derives from its rows.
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

        read_command(self.group, name, summary, args=(within_days_arg(default_days),))(handler)
        return handler


def area_commands(group: str) -> AreaCommands:
    """Bind report registrars to one command group for an area module."""
    return AreaCommands(group)


# Transitional group-first wrappers while area modules move to
# area-bound rows; deleted when the last module converts.
def summary_command(group, summary, fn, *, dated=False):  # type: ignore[no-untyped-def]
    return area_commands(group).summary(summary, fn, dated=dated)


def report_command(group, name, summary, fn):  # type: ignore[no-untyped-def]
    return area_commands(group).report(name, summary, fn)


def dated_command(group, name, summary, fn):  # type: ignore[no-untyped-def]
    return area_commands(group).dated(name, summary, fn)


def on_command(group, name, summary, fn):  # type: ignore[no-untyped-def]
    return area_commands(group).on(name, summary, fn)


def period_command(group, name, summary, fn):  # type: ignore[no-untyped-def]
    return area_commands(group).period(name, summary, fn)


def code_command(group, name, summary, arg, fn, *, help="", optional=False):  # type: ignore[no-untyped-def]
    return area_commands(group).code(name, summary, arg, fn, help=help, optional=optional)


def window_command(group, name, summary, key, fn, *, default_days, totals=None):  # type: ignore[no-untyped-def]
    return area_commands(group).window(
        name, summary, key, fn, default_days=default_days, totals=totals
    )
