"""Packaging commands: summary, expiring lots, pallet locations."""

from creamline.commands_rows import (
    report_command,
    summary_command,
    window_command,
)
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


report_command(
    "packaging",
    "pallet-locations",
    "stored pallets and units grouped by location",
    pallet_locations,
)


report_command(
    "packaging", "label-reprints", "label reprint pressure per batch and reason", label_reprints
)
