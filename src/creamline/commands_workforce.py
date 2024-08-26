"""Workforce commands: summary and training expiry report."""

from __future__ import annotations

from datetime import date

from creamline.commands import (
    Context,
    read_command,
    summary_command,
    within_days_arg,
    within_days_value,
)
from creamline.declarations import Value
from creamline.domain_workforce import training_expiring, workforce_summary

summary_command(
    "workforce",
    "staff, who is away today, training expiring soon",
    workforce_summary,
    dated=True,
)


@read_command(
    "workforce",
    "training-expiring",
    "training records expiring inside a window",
    args=(within_days_arg(60),),
)
def expiring(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    days = within_days_value(args, 60)
    rows = training_expiring(ctx.store, date.today(), days)
    return {"within_days": days, "training": rows, "count": len(rows)}
