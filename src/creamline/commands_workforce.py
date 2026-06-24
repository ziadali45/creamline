"""Workforce commands: summary, training expiry, training matrix."""

from creamline.commands import ON_ARG, Context, date_value, write_command
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_labour_analytics import labour_cost_report
from creamline.domain_roster_flow import roster_flow_report
from creamline.domain_training import build_refresher_plans
from creamline.domain_training_reports import (
    assessment_report,
    refresher_register,
    session_register,
    training_compliance,
)
from creamline.domain_workforce import training_expiring, training_matrix, workforce_summary
from creamline.domain_workforce_analytics import competency_coverage_report
from creamline.domain_workforce_depth import competency_coverage, overtime_report
from creamline.domain_workforce_integrity import workforce_integrity_report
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
workforce.period(
    "roster-flow",
    "absence load, shift fill, swaps, and roster conflicts",
    roster_flow_report,
)
workforce.on("swap-register", "open shift swaps and acceptance rate", swap_register)

workforce.dated("training-compliance", "mandatory-skill gaps for active staff", training_compliance)
workforce.period("session-register", "course sessions and enrolment outcomes", session_register)
workforce.period("assessments", "assessment attempts and pass share by skill", assessment_report)
workforce.dated("refresher-register", "live refresher plans by urgency", refresher_register)
workforce.on(
    "competency-analytics",
    "role cover, single points of failure, expiry and training pace",
    competency_coverage_report,
)
workforce.period(
    "workforce-integrity",
    "hours, absence, overtime, and training agreed",
    workforce_integrity_report,
)
workforce.period(
    "labour-analytics",
    "shift and overtime cost by role, absence, and cost per batch",
    labour_cost_report,
)


@write_command(
    "workforce",
    "build-refresher-plans",
    "strike refresher plans for competencies lapsing inside the window",
    args=(ON_ARG,),
)
def build_refreshers(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return build_refresher_plans(ctx.store, date_value(args), ctx.actor.name)
