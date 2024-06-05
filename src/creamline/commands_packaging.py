"""Packaging commands: summary and expiring lots."""

from __future__ import annotations

from datetime import date

from creamline.commands import Arg, Context, command
from creamline.declarations import Value
from creamline.domain_packaging import expiring_lots, packaging_summary


@command("packaging", "summary", "read", "runs, lots, available units and value")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return packaging_summary(ctx.store, date.today())


@command(
    "packaging",
    "expiring-lots",
    "read",
    "available lots expiring within a window, soonest first",
    args=(Arg("within-days", "int", default=14, help="horizon in days"),),
)
def expiring(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    within = int(args["within-days"]) if args["within-days"] is not None else 14
    lots = expiring_lots(ctx.store, date.today(), within)
    lots.sort(key=lambda row: str(row["expires_on"]))
    return {
        "within_days": within,
        "lots": lots,
        "count": len(lots),
        "value_at_risk_cents": sum(int(str(row["value_cents"])) for row in lots),
    }
