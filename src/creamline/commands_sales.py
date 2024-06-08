"""Sales commands: summary, FEFO fulfilment, invoicing, receivables."""

from __future__ import annotations

from datetime import date

from creamline.commands import Arg, Context, command
from creamline.declarations import Value
from creamline.domain_sales import (
    fulfil_order,
    invoice_order,
    order_total_cents,
    receivables,
    sales_summary,
)
from creamline.units import format_cents, parse_date


@command("sales", "summary", "read", "customers, orders, invoices, outstanding, expenses")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return sales_summary(ctx.store, date.today())


@command(
    "sales",
    "order-total",
    "read",
    "exact total of one order in cents",
    args=(Arg("order", positional=True, required=True, help="order code"),),
)
def order_total(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    ctx.store.get("sales_order", str(args["order"]))
    total = order_total_cents(ctx.store, str(args["order"]))
    return {"order": args["order"], "total_cents": total, "total": format_cents(total)}


@command(
    "sales",
    "fulfil",
    "write",
    "allocate finished lots FEFO to a confirmed order, all-or-nothing",
    args=(Arg("order", positional=True, required=True, help="order code"),),
)
def fulfil(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return fulfil_order(ctx.store, str(args["order"]), ctx.actor.name)


@command(
    "sales",
    "invoice-order",
    "write",
    "raise an invoice for a fulfilled order on customer terms",
    args=(
        Arg("order", positional=True, required=True, help="order code"),
        Arg("invoice", required=True, help="new invoice code"),
        Arg("issued-on", help="date YYYY-MM-DD, default today"),
    ),
)
def invoice(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    issued = parse_date(str(args["issued-on"]), "issued-on") if args["issued-on"] else date.today()
    record = invoice_order(
        ctx.store, str(args["order"]), str(args["invoice"]), issued, ctx.actor.name
    )
    return {
        "invoice": record["code"],
        "customer": record["customer"],
        "amount_cents": record["amount_cents"],
        "due_on": record["due_on"],
        "status": record["status"],
    }


@command(
    "sales",
    "receivables",
    "read",
    "outstanding invoices aged into buckets as of a date",
    args=(Arg("on", help="date YYYY-MM-DD, default today"),),
)
def receivables_report(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = parse_date(str(args["on"]), "on") if args["on"] else date.today()
    return receivables(ctx.store, on)
