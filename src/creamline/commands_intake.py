"""Intake commands: summary, valuation, quality, dock and tier reports."""

from __future__ import annotations

from creamline.commands import (
    Arg,
    Context,
    code_arg,
    read_command,
    write_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_intake import (
    intake_summary,
    load_value_cents,
    quality_report,
    supplier_statement,
)
from creamline.domain_intake_analytics import intake_dock_report
from creamline.domain_intake_integrity import intake_integrity_report
from creamline.domain_payment_tiers import payment_tier_report
from creamline.units import format_cents

intake = area_commands("intake")


intake.summary("loads and volume by status, weighted composition", intake_summary)


@read_command(
    "intake",
    "value",
    "exact payment value of one load under its contract",
    args=(code_arg("intake"),),
)
def value(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.get("milk_intake", str(args["intake"]))
    result = load_value_cents(ctx.store, record)
    result["value"] = format_cents(int(str(result["value_cents"])))
    return result


intake.report("quality-report", "flagged received loads and test outcomes", quality_report)


@write_command(
    "intake",
    "accept",
    "accept a load if every quality limit passes (named failures otherwise)",
    args=(code_arg("intake"),),
)
def accept(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.transition("milk_intake", str(args["intake"]), "accepted", ctx.actor.name)
    return {"intake": record["code"], "status": record["status"]}


@read_command(
    "intake",
    "supplier-statement",
    "one supplier's priced loads and totals for a YYYY-MM period",
    args=(
        code_arg("supplier"),
        Arg("period", required=True, help="period as YYYY-MM"),
    ),
)
def statement(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    result = supplier_statement(ctx.store, str(args["supplier"]), str(args["period"]))
    result["total_value"] = format_cents(int(str(result["total_value_cents"])))
    return result


intake.period("dock-analytics", "dock flow, headroom, tests, notices, slots", intake_dock_report)
intake.period("payment-tiers", "earned premium tiers and contract commitment", payment_tier_report)


intake.period(
    "intake-integrity",
    "intake integrity: milk loads, dock tests, and rejection notices agreed",
    intake_integrity_report,
)
