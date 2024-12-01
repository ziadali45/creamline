"""Workforce commands: summary, training expiry, training matrix."""

from creamline.commands_rows import (
    dated_command,
    on_command,
    period_command,
    summary_command,
    window_command,
)
from creamline.domain_workforce import training_expiring, training_matrix, workforce_summary
from creamline.domain_workforce_depth import competency_coverage, overtime_report
from creamline.domain_workforce_reports import swap_register, timesheet_report

summary_command(
    "workforce", "staff, who is away today, training expiring soon", workforce_summary, dated=True
)

window_command(
    "workforce",
    "training-expiring",
    "training records expiring inside a window",
    "training",
    training_expiring,
    default_days=60,
)


dated_command(
    "workforce",
    "training-matrix",
    "per-person held, expired, and missing required courses",
    training_matrix,
)


period_command(
    "workforce", "overtime", "approved overtime minutes and pay by person", overtime_report
)
on_command(
    "workforce", "competency-coverage", "competent cover per required skill", competency_coverage
)
period_command("workforce", "timesheets", "paid minutes by person and long weeks", timesheet_report)
on_command("workforce", "swap-register", "open shift swaps and acceptance rate", swap_register)
