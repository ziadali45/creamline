"""Dairy commands: summary and churn yield."""

from __future__ import annotations

from creamline.commands_rows import (
    code_command,
    period_command,
    report_command,
    summary_command,
)
from creamline.domain_dairy import churn_yield, dairy_summary, whey_value
from creamline.domain_dairy_lines import packing_report, separation_report, separator_efficiency

summary_command(
    "dairy", "cream status, butter totals, yoghurt status, whey by disposition", dairy_summary
)


code_command(
    "dairy",
    "churn-yield",
    "butter recovery against the fat ceiling for one churn",
    "churn",
    churn_yield,
    help="butter churn code",
)


period_command(
    "dairy",
    "whey-value",
    "used animal-feed whey priced under its contract for a period",
    whey_value,
)


period_command(
    "dairy",
    "separation-report",
    "separator totals and fat recovery for a period",
    separation_report,
)


report_command("dairy", "packing-report", "unpacked butter and yoghurt remainders", packing_report)


code_command(
    "dairy",
    "separator-efficiency",
    "fat recovery and skim account for one separator run",
    "run",
    separator_efficiency,
    help="separator run code",
)
