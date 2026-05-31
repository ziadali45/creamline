"""Retail commands: gift-card summary and balance check."""

from creamline.commands import Context, code_arg, read_command
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_gift_card_analytics import gift_card_flow_report
from creamline.domain_retail import retail_summary
from creamline.domain_retail_analytics import loyalty_liability_report
from creamline.domain_retail_flow import retail_flow_report
from creamline.domain_retail_ops import (
    click_collect_report,
    returns_wastage_report,
    shop_floor_report,
)
from creamline.domain_retail_reports import (
    gift_card_ageing,
    loyalty_report,
    promotion_report,
    till_report,
)
from creamline.domain_shelf_price import shelf_price_report
from creamline.domain_shrink_analytics import shrink_report
from creamline.summaries import pick

retail = area_commands("retail")


retail.summary("gift cards, outstanding balance, cards expiring soon", retail_summary, dated=True)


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
        **pick(record, "status", "initial_cents", "balance_cents"),
        "spent_cents": spent,
        "expires_on": record["expires_on"],
    }


retail.on("loyalty", "members by tier and points liability", loyalty_report)
retail.period("promotions", "promotions overlapping a period", promotion_report)
retail.period("till-variance", "till counts against expected takings", till_report)
retail.on("gift-card-ageing", "gift-card liability by time to expiry", gift_card_ageing)
retail.period(
    "gift-card-flow", "issuance, redemption and liability movement", gift_card_flow_report
)

retail.period(
    "returns-wastage", "refunds and wastage by reason and product", returns_wastage_report
)
retail.period("click-collect", "fulfilment, no-shows, lead time", click_collect_report)
retail.on("shop-floor", "labels expiring soon and stuck transfers", shop_floor_report)
retail.on(
    "loyalty-liability",
    "points and gift-card liability, breakage, dormancy",
    loyalty_liability_report,
)
retail.period("shrink", "wastage, count and till variance, markdown, refunds", shrink_report)

retail.period(
    "retail-flow",
    "loyalty, gift-card, promotion, till, and wastage flow",
    retail_flow_report,
)
retail.period(
    "shelf-price",
    "shelf, list, promotion, and stall price agreement",
    shelf_price_report,
)
