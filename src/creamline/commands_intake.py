"""Intake commands: summary, load valuation, quality report, accept."""

from __future__ import annotations

from creamline.commands import Arg, Context, command
from creamline.declarations import Value
from creamline.domain_intake import intake_summary, load_value_cents, quality_report
from creamline.units import format_cents


@command("intake", "summary", "read", "loads and volume by status, weighted composition")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return intake_summary(ctx.store)


@command(
    "intake",
    "value",
    "read",
    "exact payment value of one load under its contract",
    args=(Arg("intake", positional=True, required=True, help="intake code"),),
)
def value(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.get("milk_intake", str(args["intake"]))
    result = load_value_cents(ctx.store, record)
    result["value"] = format_cents(int(result["value_cents"]))  # type: ignore[arg-type]
    return result


@command("intake", "quality-report", "read", "flagged received loads and test outcomes")
def quality(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return quality_report(ctx.store)


@command(
    "intake",
    "accept",
    "write",
    "accept a load if every quality limit passes (named failures otherwise)",
    args=(Arg("intake", positional=True, required=True, help="intake code"),),
)
def accept(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.transition("milk_intake", str(args["intake"]), "accepted", ctx.actor.name)
    return {"intake": record["code"], "status": record["status"]}
