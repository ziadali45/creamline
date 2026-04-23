"""Safety commands: summary, overdue HACCP, recall scope, lab failures."""

from __future__ import annotations

from datetime import date
from typing import cast

from creamline.commands import (
    ON_ARG,
    Context,
    date_value,
    read_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_deviation_closure import deviation_closure_report
from creamline.domain_haccp_lab_analytics import haccp_lab_report
from creamline.domain_haccp_reports import (
    exercise_report,
    incident_register,
    limit_register,
    monitoring_compliance,
    notification_coverage,
)
from creamline.domain_hygiene_analytics import hygiene_analytics_report
from creamline.domain_recall_readiness import recall_readiness_report
from creamline.domain_safety import safety_summary, swab_report, trace_scope
from creamline.domain_safety_actions import corrective_register, drill_report
from creamline.domain_safety_flow import safety_flow_report
from creamline.domain_safety_hygiene import changeover_report, pest_report

safety = area_commands("safety")


safety.summary(
    "samples, lab failures, overdue HACCP, recalls, trace links", safety_summary, dated=True
)


@read_command("safety", "overdue-checks", "pending HACCP checks past due on a date", args=(ON_ARG,))
def overdue(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    overdue_rows = cast(list[dict[str, object]], safety_summary(ctx.store, on)["haccp_overdue"])
    return {"on": on.isoformat(), "overdue": overdue_rows, "count": len(overdue_rows)}


safety.code(
    "recall-scope",
    "every record reachable from a code through trace links",
    "code",
    trace_scope,
    help="lot or record code to walk from",
)


@read_command("safety", "lab-failures", "lab results over their limit")
def lab_failures(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    report = safety_summary(ctx.store, date.today())
    failures = cast(list[dict[str, object]], report["lab_failures"])
    return {"failures": failures, "count": len(failures)}


safety.window(
    "swab-failures",
    "failing ATP hygiene swabs in a recent window",
    "swabs",
    swab_report,
    default_days=7,
)


safety.on("corrective-register", "open corrective actions, overdue first", corrective_register)


safety.report("drill-report", "recall drill pass rate and trace evidence", drill_report)


safety.window(
    "changeovers",
    "allergen changeovers awaiting verification in a recent window",
    "changeovers",
    changeover_report,
    default_days=30,
)


safety.on("pest-report", "latest pest visit per area and overdue areas", pest_report)


safety.period(
    "monitoring-compliance", "critical-limit monitoring by checkpoint", monitoring_compliance
)

safety.dated("incident-register", "deviation incidents, open and critical first", incident_register)

safety.period("exercise-report", "recall exercise pass evidence and trace speed", exercise_report)

safety.code(
    "notification-coverage",
    "customer notification coverage for one recall",
    "recall",
    notification_coverage,
)

safety.dated("limit-register", "active critical limits and latest verdicts", limit_register)

safety.period(
    "deviation-closure",
    "deviation closure time, SLA pressure, repeats, linkage",
    deviation_closure_report,
)

safety.on(
    "recall-readiness",
    "open recall coverage, readiness score, practice recency",
    recall_readiness_report,
)

safety.period(
    "hygiene-analytics",
    "swab pass and margin, changeover verification, pest coverage",
    hygiene_analytics_report,
)

safety.period(
    "haccp-lab-analytics",
    "HACCP due cohort lateness and recurrence, lab limits and failures",
    haccp_lab_report,
)

safety.period(
    "safety-flow",
    "corrective, hygiene, recall, drill, and check flow",
    safety_flow_report,
)
