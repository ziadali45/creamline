"""Dairy commands: summary and churn yield."""

from __future__ import annotations

from creamline.commands_rows import area_commands
from creamline.domain_dairy import churn_yield, dairy_summary, whey_value
from creamline.domain_dairy_lines import packing_report, separation_report, separator_efficiency

dairy = area_commands("dairy")


dairy.summary("cream status, butter totals, yoghurt status, whey by disposition", dairy_summary)


dairy.code(
    "churn-yield",
    "butter recovery against the fat ceiling for one churn",
    "churn",
    churn_yield,
    help="butter churn code",
)


dairy.period(
    "whey-value", "used animal-feed whey priced under its contract for a period", whey_value
)


dairy.period(
    "separation-report", "separator totals and fat recovery for a period", separation_report
)


dairy.report("packing-report", "unpacked butter and yoghurt remainders", packing_report)


dairy.code(
    "separator-efficiency",
    "fat recovery and skim account for one separator run",
    "run",
    separator_efficiency,
    help="separator run code",
)
