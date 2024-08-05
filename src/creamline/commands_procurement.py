"""Procurement commands: summary and order total."""

from __future__ import annotations

from datetime import date

from creamline.commands import Arg, Context, read_command
from creamline.declarations import Value
from creamline.domain_procurement import order_total_cents, procurement_summary


@read_command(
    "procurement",
    "summary",
    "vendors, orders, overdue deliveries, open order value",
)
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return procurement_summary(ctx.store, date.today())


@read_command(
    "procurement",
    "order-total",
    "line totals and exact order value for one purchase order",
    args=(Arg("order", positional=True, required=True, help="purchase order code"),),
)
def total(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return order_total_cents(ctx.store, str(args["order"]))
