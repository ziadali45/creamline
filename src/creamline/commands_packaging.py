"""Packaging commands: summary, expiring lots, pallet locations."""

from creamline.commands import (
    Context,
    read_command,
    summary_command,
    window_command,
)
from creamline.declarations import Value
from creamline.domain_packaging import (
    expiring_lots,
    label_reprints,
    packaging_summary,
    pallet_locations,
)

summary_command("packaging", "runs, lots, available units and value", packaging_summary, dated=True)

window_command(
    "packaging",
    "expiring-lots",
    "available lots expiring within a window, soonest first",
    "lots",
    expiring_lots,
    default_days=14,
    totals=lambda rows: {"value_at_risk_cents": sum(int(str(row["value_cents"])) for row in rows)},
)


@read_command(
    "packaging",
    "pallet-locations",
    "stored pallets and units grouped by location",
)
def locations(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return pallet_locations(ctx.store)


@read_command(
    "packaging",
    "label-reprints",
    "label reprint pressure per batch and reason",
)
def reprints(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return label_reprints(ctx.store)
