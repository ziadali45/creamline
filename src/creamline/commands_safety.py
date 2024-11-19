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
from creamline.commands_rows import (
    code_command,
    on_command,
    report_command,
    summary_command,
    window_command,
)
from creamline.declarations import Value
from creamline.domain_safety import safety_summary, swab_report, trace_scope
from creamline.domain_safety_actions import corrective_register, drill_report
from creamline.domain_safety_hygiene import changeover_report, pest_report

summary_command(
    "safety",
    "samples, lab failures, overdue HACCP, recalls, trace links",
    safety_summary,
    dated=True,
)


@read_command("safety", "overdue-checks", "pending HACCP checks past due on a date", args=(ON_ARG,))
def overdue(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    overdue_rows = cast(list[dict[str, object]], safety_summary(ctx.store, on)["haccp_overdue"])
    return {"on": on.isoformat(), "overdue": overdue_rows, "count": len(overdue_rows)}


code_command(
    "safety",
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


window_command(
    "safety",
    "swab-failures",
    "failing ATP hygiene swabs in a recent window",
    "swabs",
    swab_report,
    default_days=7,
)


on_command(
    "safety", "corrective-register", "open corrective actions, overdue first", corrective_register
)


report_command("safety", "drill-report", "recall drill pass rate and trace evidence", drill_report)


window_command(
    "safety",
    "changeovers",
    "allergen changeovers awaiting verification in a recent window",
    "changeovers",
    changeover_report,
    default_days=30,
)


on_command("safety", "pest-report", "latest pest visit per area and overdue areas", pest_report)
