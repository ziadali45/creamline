"""Workforce commands: summary, training expiry, training matrix."""

from creamline.commands_rows import area_commands
from creamline.domain_workforce import training_expiring, training_matrix, workforce_summary
from creamline.domain_workforce_depth import competency_coverage, overtime_report
from creamline.domain_workforce_reports import swap_register, timesheet_report

workforce = area_commands("workforce")


workforce.summary("staff, who is away today, training expiring soon", workforce_summary, dated=True)

workforce.window(
    "training-expiring",
    "training records expiring inside a window",
    "training",
    training_expiring,
    default_days=60,
)


workforce.dated(
    "training-matrix", "per-person held, expired, and missing required courses", training_matrix
)


workforce.period("overtime", "approved overtime minutes and pay by person", overtime_report)
workforce.on("competency-coverage", "competent cover per required skill", competency_coverage)
workforce.period("timesheets", "paid minutes by person and long weeks", timesheet_report)
workforce.on("swap-register", "open shift swaps and acceptance rate", swap_register)
