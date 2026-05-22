"""Cell builders for retail flow reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import WEEKDAYS, date_of, int_field


def loyalty_cells(members: list[Record], transactions: list[Record]) -> dict[str, object]:
    """Members joined and points moved in the period."""
    earned = [row for row in transactions if row["kind"] == "earn"]
    redeemed = [row for row in transactions if row["kind"] == "redeem"]
    by_member = {
        member: {
            "transactions": len(group),
            "points": sum(int_field(row, "points") for row in group),
            "spend_cents": sum(int_field(row, "spend_cents") for row in group),
        }
        for member, group in sorted(grouped_by(transactions, "member").items())
    }
    return {
        "members_joined": len(members),
        "members_by_status": count_by(members, "status"),
        "members_by_tier": count_by(members, "tier"),
        "transactions": len(transactions),
        "by_kind": count_by(transactions, "kind"),
        "points_earned": sum(int_field(row, "points") for row in earned),
        "points_redeemed": -sum(int_field(row, "points") for row in redeemed),
        "net_points": sum(int_field(row, "points") for row in transactions),
        "spend_cents": sum(int_field(row, "spend_cents") for row in transactions),
        "earn_spend_cents": sum(int_field(row, "spend_cents") for row in earned),
        "points_per_100_cents_x100": (
            sum(int_field(row, "points") for row in earned)
            * 10_000
            // sum(int_field(row, "spend_cents") for row in earned)
            if earned and sum(int_field(row, "spend_cents") for row in earned)
            else None
        ),
        "active_members": len(by_member),
        "by_member": by_member,
        "spend_distribution_cents": distribution(
            int_field(row, "spend_cents") for row in transactions
        ),
    }


def gift_cells(cards: list[Record], redemptions: list[Record], end: date) -> dict[str, object]:
    """Gift cards sold and redeemed in the period."""
    amounts = [int_field(row, "amount_cents") for row in redemptions]
    return {
        "cards_sold": len(cards),
        "cards_by_status": count_by(cards, "status"),
        "initial_cents": sum(int_field(row, "initial_cents") for row in cards),
        "balance_cents": sum(int_field(row, "balance_cents") for row in cards),
        "redemptions": len(redemptions),
        "redeemed_cents": sum(amounts),
        "redemption_distribution_cents": distribution(amounts),
        "cards_redeemed": len({str(row["card"]) for row in redemptions}),
        "redeemed_share_bp": ratio_bp_or_none(
            sum(amounts), sum(int_field(row, "initial_cents") for row in cards)
        ),
        "expiring_within_30d_codes": sorted(
            str(row["code"])
            for row in cards
            if row["status"] == "active"
            and (expires := date_of(row.get("expires_on"))) is not None
            and end <= expires <= end.fromordinal(end.toordinal() + 30)
        ),
        "purchasers": sorted({str(row["purchaser"]) for row in cards if row["purchaser"]}),
    }


def promotion_cells(promotions: list[Record], end: date) -> dict[str, object]:
    """Promotions overlapping the period end."""
    return {
        "promotions": len(promotions),
        "by_status": count_by(promotions, "status"),
        "by_product": count_by(promotions, "product_name"),
        "discount_bp": distribution(int_field(row, "discount_bp") for row in promotions),
        "minimum_spend_cents": distribution(
            int_field(row, "minimum_spend_cents") for row in promotions
        ),
        "active_at_period_end_codes": sorted(
            str(row["code"])
            for row in promotions
            if (starts := date_of(row.get("starts_on"))) is not None
            and (ends := date_of(row.get("ends_on"))) is not None
            and starts <= end <= ends
        ),
        "window_days": distribution(
            (ends - starts).days + 1
            for row in promotions
            if (starts := date_of(row.get("starts_on"))) is not None
            and (ends := date_of(row.get("ends_on"))) is not None
        ),
    }


def till_wastage_cells(tills: list[Record], wastage: list[Record]) -> dict[str, object]:
    """Till reconciliations and shop wastage in the period."""
    variances = [
        int_field(row, "cash_cents")
        + int_field(row, "card_cents")
        - int_field(row, "expected_cents")
        for row in tills
    ]
    return {
        "tills": len(tills),
        "tills_by_status": count_by(tills, "status"),
        "expected_cents": sum(int_field(row, "expected_cents") for row in tills),
        "cash_cents": sum(int_field(row, "cash_cents") for row in tills),
        "card_cents": sum(int_field(row, "card_cents") for row in tills),
        "variance_cents": sum(variances),
        "variance_distribution_cents": distribution(variances),
        "short_tills": sum(1 for value in variances if value < 0),
        "over_tills": sum(1 for value in variances if value > 0),
        "by_till": {
            till: {
                "days": len(group),
                "expected_cents": sum(int_field(row, "expected_cents") for row in group),
                "variance_cents": sum(
                    int_field(row, "cash_cents")
                    + int_field(row, "card_cents")
                    - int_field(row, "expected_cents")
                    for row in group
                ),
            }
            for till, group in sorted(grouped_by(tills, "till").items())
        },
        "wastage_rows": len(wastage),
        "wasted_units": sum(int_field(row, "units") for row in wastage),
        "wastage_value_cents": sum(
            int_field(row, "units") * int_field(row, "unit_cost_cents") for row in wastage
        ),
        "wastage_by_reason": count_by(wastage, "reason"),
        "wastage_by_product": count_by(wastage, "product_name"),
        "wasted_by_weekday": count_by(
            wastage,
            lambda row: WEEKDAYS[(date_of(row.get("wasted_on")) or date(2000, 1, 3)).weekday()],
        ),
    }
