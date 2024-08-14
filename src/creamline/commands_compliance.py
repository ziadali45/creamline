"""Compliance commands: summary and expiring certificates."""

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
from creamline.domain_compliance import compliance_summary, expiring_certificates

summary_command(
    "compliance",
    "inspections, overdue corrective actions, certificates expiring soon",
    compliance_summary,
    dated=True,
)


@read_command(
    "compliance",
    "expiring",
    "active certificates expiring inside a window",
    args=(within_days_arg(60),),
)
def expiring(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    days = within_days_value(args, 60)
    rows = expiring_certificates(ctx.store, date.today(), days)
    return {"within_days": days, "certificates": rows, "count": len(rows)}
