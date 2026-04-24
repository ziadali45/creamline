"""Commercial commands: summary, current price, conversion."""

from creamline.commands import (
    Arg,
    Context,
    code_arg,
    read_command,
    write_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_commercial import (
    commercial_summary,
    convert_quotation,
    current_price,
    quotation_total_cents,
)
from creamline.domain_commercial_flow import commercial_flow_report
from creamline.domain_commercial_reports import (
    credit_exposure,
    discount_register,
    price_change_register,
    sales_target_attainment,
)
from creamline.domain_quotation_analytics import quotation_economics_report

commercial = area_commands("commercial")


commercial.summary("active prices, quotations, open quoted value", commercial_summary, dated=True)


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


commercial.on("discount-register", "active discount agreements and expiry", discount_register)
commercial.on(
    "price-changes", "price moves awaiting approval or application", price_change_register
)
commercial.on("credit-exposure", "open balances against credit limits", credit_exposure)
commercial.period(
    "target-attainment", "channel targets versus invoices issued", sales_target_attainment
)

commercial.period(
    "quotation-economics",
    "quotation funnel, win rate, and quoted discount depth",
    quotation_economics_report,
)

commercial.period(
    "commercial-flow",
    "quotation, price, discount, terms, and target flow",
    commercial_flow_report,
)
