"""Commercial commands: summary, current price, conversion."""

from creamline.commands import (
    Arg,
    Context,
    code_arg,
    read_command,
    write_command,
)
from creamline.commands_rows import on_command, period_command, summary_command
from creamline.declarations import Value
from creamline.domain_commercial import (
    commercial_summary,
    convert_quotation,
    current_price,
    quotation_total_cents,
)
from creamline.domain_commercial_reports import (
    credit_exposure,
    discount_register,
    price_change_register,
    sales_target_attainment,
)

summary_command(
    "commercial", "active prices, quotations, open quoted value", commercial_summary, dated=True
)


@read_command(
    "commercial",
    "current-price",
    "the one active price for a product on a channel",
    args=(
        Arg("product", positional=True, required=True, help="product name"),
        Arg(
            "channel",
            required=True,
            choices=("wholesale", "retail", "market", "subscription"),
            help="sales channel",
        ),
    ),
)
def price(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    cents = current_price(ctx.store, str(args["product"]), str(args["channel"]))
    return {
        "product_name": args["product"],
        "channel": args["channel"],
        "price_cents": cents,
        "priced": cents is not None,
    }


@read_command(
    "commercial",
    "quotation-total",
    "exact total of one quotation over its live lines",
    args=(code_arg("quotation"),),
)
def total(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.get("quotation", str(args["quotation"]))
    return {
        "quotation": record["code"],
        "status": record["status"],
        "total_cents": quotation_total_cents(ctx.store, str(record["code"])),
    }


@write_command(
    "commercial",
    "convert-quotation",
    "create one draft sales order from an accepted quotation",
    args=(
        code_arg("quotation"),
        Arg("order", required=True, help="new sales order code"),
    ),
)
def convert(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return convert_quotation(ctx.store, str(args["quotation"]), str(args["order"]), ctx.actor.name)


on_command(
    "commercial", "discount-register", "active discount agreements and expiry", discount_register
)
on_command(
    "commercial",
    "price-changes",
    "price moves awaiting approval or application",
    price_change_register,
)
on_command("commercial", "credit-exposure", "open balances against credit limits", credit_exposure)
period_command(
    "commercial",
    "target-attainment",
    "channel targets versus invoices issued",
    sales_target_attainment,
)
