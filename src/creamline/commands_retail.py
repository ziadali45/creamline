"""Retail commands: gift-card summary and balance check."""

from creamline.commands import Arg, Context, read_command, summary_command
from creamline.declarations import Value
from creamline.domain_retail import retail_summary

summary_command(
    "retail",
    "gift cards, outstanding balance, cards expiring soon",
    retail_summary,
    dated=True,
)


@read_command(
    "retail",
    "card-balance",
    "balance and status for one gift card",
    args=(Arg("card", positional=True, required=True, help="gift card code"),),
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
