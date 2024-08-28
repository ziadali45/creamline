"""Packaging commands: summary and expiring lots."""

from creamline.commands import summary_command, window_command
from creamline.domain_packaging import expiring_lots, packaging_summary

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
