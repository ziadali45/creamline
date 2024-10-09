"""Finance commands: summary and unmatched bank lines."""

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
from creamline.domain_finance import finance_summary, unmatched_bank, vat_net_cents
from creamline.domain_payment_plans import (
    create_payment_plan,
    pay_instalment,
    plan_position,
)

summary_command(
    "finance",
    "credits issued, VAT net filed, unmatched bank lines",
    finance_summary,
    dated=True,
)


@read_command(
    "finance",
    "unmatched-bank",
    "bank statement lines not yet matched to a payment",
)
def unmatched(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    rows = unmatched_bank(ctx.store)
    return {
        "lines": rows,
        "count": len(rows),
        "total_cents": sum(int(str(row["amount_cents"])) for row in rows),
    }


@read_command(
    "finance",
    "vat-position",
    "net VAT per filed return: positive payable, negative reclaim",
)
def vat_position(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    rows = [
        {
            "code": row["code"],
            "period": row["period"],
            "output_tax_cents": row["output_tax_cents"],
            "input_tax_cents": row["input_tax_cents"],
            "net_cents": vat_net_cents(row),
        }
        for row in ctx.store.all_records("vat_return", filters={"status": "filed"})
    ]
    rows.sort(key=lambda row: str(row["period"]))
    return {
        "returns": rows,
        "count": len(rows),
        "net_cents": sum(int(str(row["net_cents"])) for row in rows),
    }


@write_command(
    "finance",
    "create-plan",
    "split one open invoice's outstanding balance into instalments",
    args=(
        Arg("plan", positional=True, required=True, help="new payment plan code"),
        Arg("invoice", required=True, help="invoice code"),
        Arg("instalments", required=True, kind="int", help="number of instalments"),
        Arg("first-due", required=True, kind="date", help="first due date YYYY-MM-DD"),
        Arg("interval-days", kind="int", default=30, help="days between instalments"),
    ),
)
def create_plan(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return create_payment_plan(
        ctx.store,
        str(args["plan"]),
        str(args["invoice"]),
        int(str(args["instalments"])),
        date_value(args, "first-due"),
        int(str(args["interval-days"] or 30)),
        ctx.actor.name,
    )


@write_command(
    "finance",
    "pay-instalment",
    "pay toward one instalment, recording a real invoice payment",
    args=(
        Arg("instalment", positional=True, required=True, help="instalment code"),
        Arg("amount-cents", required=True, kind="int", help="payment in cents"),
        ON_ARG,
    ),
)
def pay(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return pay_instalment(
        ctx.store,
        str(args["instalment"]),
        int(str(args["amount-cents"])),
        date_value(args),
        ctx.actor.name,
    )


@read_command(
    "finance",
    "plan-position",
    "instalment schedule, paid total, and overdue instalments",
    args=(Arg("plan", positional=True, required=True, help="payment plan code"),),
)
def position(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return plan_position(ctx.store, str(args["plan"]), date.today())
