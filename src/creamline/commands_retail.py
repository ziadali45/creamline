"""Retail commands: gift-card summary and balance check."""

from creamline.commands import Context, code_arg, read_command
from creamline.commands_rows import on_command, period_command, summary_command
from creamline.declarations import Value
from creamline.domain_retail import retail_summary
from creamline.domain_retail_reports import (
    gift_card_ageing,
    loyalty_report,
    promotion_report,
    till_report,
)

summary_command(
    "retail", "gift cards, outstanding balance, cards expiring soon", retail_summary, dated=True
)


@read_command(
    "retail",
    "card-balance",
    "balance and status for one gift card",
    args=(code_arg("card", "gift card code"),),
)
def balance(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.get("gift_card", str(args["card"]))
    spent = int(record["initial_cents"] or 0) - int(record["balance_cents"] or 0)
    return {
        "card": record["code"],
        "status": record["status"],
        "initial_cents": record["initial_cents"],
        "balance_cents": record["balance_cents"],
        "spent_cents": spent,
        "expires_on": record["expires_on"],
    }


on_command("retail", "loyalty", "members by tier and points liability", loyalty_report)
period_command("retail", "promotions", "promotions overlapping a period", promotion_report)
period_command("retail", "till-variance", "till counts against expected takings", till_report)
on_command("retail", "gift-card-ageing", "gift-card liability by time to expiry", gift_card_ageing)
