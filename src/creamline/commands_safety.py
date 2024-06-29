"""Safety commands: summary, overdue HACCP, recall scope, lab failures."""

from __future__ import annotations

from datetime import date
from typing import cast

from creamline.commands import ON_ARG, Arg, Context, date_value, read_command
from creamline.declarations import Value
from creamline.domain_safety import safety_summary, trace_scope


@read_command("safety", "summary", "samples, lab failures, overdue HACCP, recalls, trace links")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return safety_summary(ctx.store, date.today())


@read_command("safety", "overdue-checks", "pending HACCP checks past due on a date", args=(ON_ARG,))
def overdue(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    overdue_rows = cast(list[dict[str, object]], safety_summary(ctx.store, on)["haccp_overdue"])
    return {"on": on.isoformat(), "overdue": overdue_rows, "count": len(overdue_rows)}


@read_command(
    "safety",
    "recall-scope",
    "every record reachable from a code through trace links",
    args=(Arg("code", positional=True, required=True, help="lot or record code to walk from"),),
)
def recall_scope(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return trace_scope(ctx.store, str(args["code"]))


@read_command("safety", "lab-failures", "lab results over their limit")
def lab_failures(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    report = safety_summary(ctx.store, date.today())
    failures = cast(list[dict[str, object]], report["lab_failures"])
    return {"failures": failures, "count": len(failures)}
