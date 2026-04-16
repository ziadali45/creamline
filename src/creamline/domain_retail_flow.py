"""Retail flow: loyalty, gift cards, promotions, tills, wastage.

Retail reports state loyalty liability, gift-card ageing,
promotions, and tills as separate registers. This report
states the shop cycle as it moved in a period: members
joined, points earned and redeemed against spend, cards
sold and redeemed, promotions overlapping the period,
till variance, and wastage value, each dated by its own
recorded date. No basket or redemption linkage between
promotions and sales is recorded: that share is ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_retail_flow_sections import (
    gift_cells,
    loyalty_cells,
    promotion_cells,
    till_wastage_cells,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import in_period, ratio_bp_or_none
from creamline.units import period_bounds, previous_period

_RETAIL_FLOW_BASIS = {
    "loyalty": "members joined and transactions dated in the period; earn rate over earn spend",
    "gift_cards": "cards sold and redemptions dated in the period; balance as it stands",
    "promotions": "promotions starting in the period, active at period end by recorded window",
    "tills_wastage": "till variance is cash plus card less "
    "expected; wastage value units x unit cost",
    "previous": "the same joined, earned, and redeemed derivations over the previous period",
}

_RETAIL_FLOW_GAPS = {
    "promotion_sales_share_bp": None,
    "basket_units": None,
    "gift_card_purchaser_member": None,
}


def _retail_headline(
    members: list[Record],
    transactions: list[Record],
    cards: list[Record],
    period: str,
) -> dict[str, object]:
    """Joined, earned, and sold totals for one period."""
    period_transactions = in_period(transactions, "transacted_on", period)
    return {
        "members_joined": len(in_period(members, "joined_on", period)),
        "points_earned": sum(
            int(row["points"] or 0) for row in period_transactions if row["kind"] == "earn"
        ),
        "spend_cents": sum(int(row["spend_cents"] or 0) for row in period_transactions),
        "cards_sold": len(in_period(cards, "sold_on", period)),
    }


def retail_flow_report(store: Store, period: str) -> dict[str, object]:
    """Loyalty, gift-card, promotion, till, and wastage flow."""
    _start, end = period_bounds(period)
    members = store.all_records("loyalty_member")
    transactions = store.all_records("loyalty_transaction")
    cards = store.all_records("gift_card")
    redemptions = store.all_records("gift_card_redemption")
    promotions = store.all_records("shop_promotion")
    tills = store.all_records("till_reconciliation")
    wastage = store.all_records("shop_wastage")
    loyalty_section = loyalty_cells(
        in_period(members, "joined_on", period),
        in_period(transactions, "transacted_on", period),
    )
    gift_section = gift_cells(
        in_period(cards, "sold_on", period),
        [
            row
            for row in in_period(redemptions, "redeemed_on", period)
            if row["status"] == "recorded"
        ],
        end,
    )
    headline = _retail_headline(members, transactions, cards, period)
    previous = _retail_headline(members, transactions, cards, previous_period(period))
    retail_sections: dict[str, object] = {
        "loyalty": loyalty_section,
        "gift_cards": gift_section,
        "promotions": promotion_cells(in_period(promotions, "starts_on", period), end),
        "tills_wastage": till_wastage_cells(
            in_period(tills, "business_on", period),
            in_period(wastage, "wasted_on", period),
        ),
        "cycle": {
            "spend_cents": loyalty_section["spend_cents"],
            "points_earned": loyalty_section["points_earned"],
            "cards_sold": gift_section["cards_sold"],
            "redeemed_cents": gift_section["redeemed_cents"],
            "redeemed_share_of_spend_bp": ratio_bp_or_none(
                int(str(gift_section["redeemed_cents"])),
                int(str(loyalty_section["spend_cents"])),
            ),
        },
        "previous": {
            "period": previous_period(period),
            **previous,
            "spend_delta_cents": int(str(headline["spend_cents"]))
            - int(str(previous["spend_cents"])),
            "joined_delta": int(str(headline["members_joined"]))
            - int(str(previous["members_joined"])),
        },
    }
    return analytics_report(
        period, _RETAIL_FLOW_BASIS, retail_sections, gaps=dict(_RETAIL_FLOW_GAPS)
    )
