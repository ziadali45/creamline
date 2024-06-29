"""Packaging commands: summary and expiring lots."""

from __future__ import annotations

from datetime import date

from creamline.commands import Context, read_command, within_days_arg, within_days_value
from creamline.declarations import Value
from creamline.domain_packaging import expiring_lots, packaging_summary


@read_command("packaging", "summary", "runs, lots, available units and value")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return packaging_summary(ctx.store, date.today())


@read_command(
    "packaging",
    "expiring-lots",
    "available lots expiring within a window, soonest first",
    args=(within_days_arg(14),),
)
def expiring(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    within = within_days_value(args, 14)
    lots = expiring_lots(ctx.store, date.today(), within)
    lots.sort(key=lambda row: str(row["expires_on"]))
    return {
        "within_days": within,
        "lots": lots,
        "count": len(lots),
        "value_at_risk_cents": sum(int(str(row["value_cents"])) for row in lots),
    }
