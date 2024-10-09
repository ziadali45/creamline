"""Sales commands: summary, FEFO fulfilment, invoicing, receivables."""

from __future__ import annotations

from datetime import date

from creamline.commands import (
    ON_ARG,
    Arg,
    Context,
    date_value,
    read_command,
    summary_command,
    write_command,
)
from creamline.declarations import Value
from creamline.domain_receivables import (
    customer_statement,
    receivables,
    sales_summary,
)
from creamline.domain_sales import (
    fulfil_order,
    invoice_order,
    order_total_cents,
)
from creamline.domain_standing_orders import (
    generate_standing_order,
    standing_orders_due,
)
from creamline.units import format_cents

summary_command(
    "sales", "customers, orders, invoices, outstanding, expenses", sales_summary, dated=True
)


@read_command(
    "sales",
    "order-total",
    "exact total of one order in cents",
    args=(Arg("order", positional=True, required=True, help="order code"),),
)
def order_total(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    ctx.store.get("sales_order", str(args["order"]))
    total = order_total_cents(ctx.store, str(args["order"]))
    return {"order": args["order"], "total_cents": total, "total": format_cents(total)}


@write_command(
    "sales",
    "fulfil",
    "allocate finished lots FEFO to a confirmed order, all-or-nothing",
    args=(Arg("order", positional=True, required=True, help="order code"),),
)
def fulfil(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return fulfil_order(ctx.store, str(args["order"]), ctx.actor.name)


@write_command(
    "sales",
    "invoice-order",
    "raise an invoice for a fulfilled order on customer terms",
    args=(
        Arg("order", positional=True, required=True, help="order code"),
        Arg("invoice", required=True, help="new invoice code"),
        Arg("issued-on", help="date YYYY-MM-DD, default today"),
    ),
)
def invoice(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    issued = date_value(args, "issued-on")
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


@read_command(
    "sales",
    "receivables",
    "outstanding invoices aged into buckets as of a date",
    args=(ON_ARG,),
)
def receivables_report(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    return receivables(ctx.store, on)


@read_command(
    "sales",
    "customer-statement",
    "one customer's invoices, payments, credits, and balance",
    args=(Arg("customer", positional=True, required=True, help="customer code"),),
)
def statement(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return customer_statement(ctx.store, str(args["customer"]), date.today())


@read_command(
    "sales",
    "standing-due",
    "active standing orders due on a date",
    args=(ON_ARG,),
)
def standing_due(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    rows = standing_orders_due(ctx.store, on)
    return {
        "on": on.isoformat(),
        "standing_orders": rows,
        "count": len(rows),
        "value_cents": sum(int(str(row["value_cents"])) for row in rows),
    }


@write_command(
    "sales",
    "generate-standing",
    "create one draft order from a standing order due on a date",
    args=(
        Arg("standing", positional=True, required=True, help="standing order code"),
        Arg("order", required=True, help="new sales order code"),
        ON_ARG,
    ),
)
def generate_standing(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return generate_standing_order(
        ctx.store,
        str(args["standing"]),
        str(args["order"]),
        date_value(args),
        ctx.actor.name,
    )
