"""Procurement commands: summary and order total."""

from __future__ import annotations

from creamline.commands import Arg, Context, read_command, summary_command
from creamline.declarations import Value
from creamline.domain_procurement import order_total_cents, procurement_summary

summary_command(
    "procurement",
    "vendors, orders, overdue deliveries, open order value",
    procurement_summary,
    dated=True,
)


@read_command(
    "procurement",
    "order-total",
    "line totals and exact order value for one purchase order",
    args=(Arg("order", positional=True, required=True, help="purchase order code"),),
)
def total(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return order_total_cents(ctx.store, str(args["order"]))
