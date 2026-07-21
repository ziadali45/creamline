"""Packaging commands: summary, expiring lots, pallet locations."""

from creamline.commands_rows import area_commands
from creamline.domain_label_compliance import label_compliance_report
from creamline.domain_packaging import (
    expiring_lots,
    label_reprints,
    packaging_summary,
    pallet_locations,
)
from creamline.domain_packaging_analytics import packaging_economics_report
from creamline.domain_packaging_integrity import packaging_integrity_report

packaging = area_commands("packaging")


packaging.summary("runs, lots, available units and value", packaging_summary, dated=True)

packaging.window(
    "expiring-lots",
    "available lots expiring within a window, soonest first",
    "lots",
    expiring_lots,
    default_days=14,
    totals=lambda rows: {"value_at_risk_cents": sum(int(str(row["value_cents"])) for row in rows)},
)


packaging.report(
    "pallet-locations", "stored pallets and units grouped by location", pallet_locations
)


packaging.report("label-reprints", "label reprint pressure per batch and reason", label_reprints)

packaging.period(
    "economics",
    "run-to-lot conversion, lot value, label spoilage and pallet coverage",
    packaging_economics_report,
)

packaging.period(
    "label-compliance",
    "label proof governance over packing, printing and reprints for a period",
    label_compliance_report,
)


packaging.period(
    "packaging-integrity",
    "packaging integrity: runs, labels, lots, pallets, and reprints agreed",
    packaging_integrity_report,
)
