"""Retail reports: loyalty liability, promotions, tills, gift cards.

Points are a liability at one cent each, promotions report the
days they actually ran inside a period, till variance is summed
exactly, and gift-card balances age into expiry buckets so
breakage is estimated from stated dates, not hope.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_retail_analytics import points_by_tier
from creamline.domain_retail_depth import POINT_VALUE_CENTS, counted_cents, till_variance_cents
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_where,
    grouped_by,
    period_report,
    period_rows,
    pick,
    ranked_by,
)
from creamline.units import date_of, period_bounds, ratio_bp


def loyalty_report(store: Store, today: date) -> dict[str, object]:
    """Members by tier, points liability, recent earn/redeem flow."""
    members = store.all_records("loyalty_member")
    active = [m for m in members if m["status"] == "active"]
    by_tier = sorted(
        (row for row in points_by_tier(active) if row["members"]), key=lambda row: str(row["tier"])
    )
    since = (today - timedelta(days=30)).isoformat()
    recent = [
        txn
        for txn in store.all_records("loyalty_transaction", filters={"status": "recorded"})
        if str(txn["transacted_on"]) >= since
    ]
    total_points = sum(int(m["points_balance"] or 0) for m in active)
    loyalty_report_figures: dict[str, object] = {
        "active_members": len(active),
        "by_tier": by_tier,
        "points_outstanding": total_points,
        "points_liability_cents": total_points * POINT_VALUE_CENTS,
        "earned_last_30d": sum(int(t["points"] or 0) for t in recent if t["kind"] == "earn"),
        "redeemed_last_30d": -sum(int(t["points"] or 0) for t in recent if t["kind"] == "redeem"),
        "top_members": [
            pick(m, "code", "name", "tier", "points_balance")
            for m in sorted(active, key=lambda m: -int(m["points_balance"] or 0))[:5]
        ],
    }
    return as_of_report(today, **loyalty_report_figures)


def _promotion_row(promo: Record, retail_start: date, retail_end: date) -> dict[str, object]:
    days = (
        min(date_of(promo["ends_on"]) or retail_end, retail_end)
        - max(date_of(promo["starts_on"]) or retail_start, retail_start)
    ).days + 1
    return {
        **pick(promo, "code", "name", "product_name", "starts_on", "ends_on", "status"),
        "discount_bp": int(promo["discount_bp"] or 0),
        "minimum_spend_cents": int(promo["minimum_spend_cents"] or 0),
        "days_in_period": days,
    }


def promotion_report(store: Store, period: str) -> dict[str, object]:
    """Promotions overlapping a period, deepest discount first."""
    retail_start, retail_end = period_bounds(period)
    promotions = [
        promo
        for promo in store.all_records("shop_promotion")
        if str(promo["starts_on"]) <= retail_end.isoformat()
        and str(promo["ends_on"]) >= retail_start.isoformat()
    ]
    rows = [_promotion_row(p, retail_start, retail_end) for p in promotions]
    promotion_report_figures: dict[str, object] = {
        "promotions": ranked_by(rows, "discount_bp"),
        "active_count": count_where(promotions, "status", "active"),
        "whole_shop_count": sum(1 for p in promotions if not p["product_name"]),
        "deepest_discount_bp": max((int(p["discount_bp"] or 0) for p in promotions), default=0),
    }
    return period_report(period, **promotion_report_figures)


def _till_row(row: Record) -> dict[str, object]:
    counted = counted_cents(row)
    return {
        **pick(row, "code", "till", "business_on", "status"),
        "expected_cents": int(str(row["expected_cents"] or 0)),
        "counted_cents": counted,
        "variance_cents": till_variance_cents(row),
        "cash_share_bp": ratio_bp(int(str(row["cash_cents"] or 0)), counted) if counted else 0,
    }


def till_report(store: Store, period: str) -> dict[str, object]:
    """Till variance by till and day, unexplained-tolerance breaches."""
    rows = period_rows(
        store, "till_reconciliation", "business_on", period, only_statuses=("recorded", "approved")
    )
    detailed = [_till_row(row) for row in rows]
    by_till = [
        {
            "till": till,
            "days": len(group),
            "expected_cents": sum(int(r["expected_cents"] or 0) for r in group),
            "variance_cents": sum(till_variance_cents(r) for r in group),
        }
        for till, group in sorted(grouped_by(rows, "till").items())
    ]
    till_report_figures: dict[str, object] = {
        "reconciliations": len(detailed),
        "total_expected_cents": sum(int(r["expected_cents"] or 0) for r in rows),
        "total_variance_cents": sum(till_variance_cents(r) for r in rows),
        "largest_shortage_cents": min((till_variance_cents(r) for r in rows), default=0),
        "awaiting_approval": count_where(rows, "status", "recorded"),
        "by_till": by_till,
        "rows": sorted(detailed, key=lambda row: (str(row["business_on"]), str(row["till"]))),
    }
    return period_report(period, **till_report_figures)


def _expiry_bucket(card: Record, today: date) -> str:
    expires = date_of(card["expires_on"])
    if expires is None:
        return "no_expiry"
    if expires < today:
        return "expired"
    if expires <= today + timedelta(days=30):
        return "within_30d"
    return "within_90d" if expires <= today + timedelta(days=90) else "later"


def gift_card_ageing(store: Store, today: date) -> dict[str, object]:
    """Outstanding gift-card liability by time to expiry."""
    cards = [
        card
        for card in store.all_records("gift_card", filters={"status": "active"})
        if int(card["balance_cents"] or 0) > 0
    ]
    grouped = grouped_by(cards, lambda card: _expiry_bucket(card, today))
    keys = ("expired", "within_30d", "within_90d", "later", "no_expiry")
    retail_buckets = {
        key: sum(int(c["balance_cents"] or 0) for c in grouped.get(key, [])) for key in keys
    }
    retail_counts = {key: len(grouped.get(key, [])) for key in keys}
    sold, liability = store.all_records("gift_card"), sum(retail_buckets.values())
    gift_card_ageing_figures: dict[str, object] = {
        "active_cards_with_balance": len(cards),
        "liability_cents": liability,
        "liability_by_expiry_cents": retail_buckets,
        "cards_by_expiry": retail_counts,
        "breakage_cents": retail_buckets["expired"],
        "redeemed_cards": count_where(sold, "status", "redeemed"),
        "average_balance_cents": (liability // len(cards) if cards else 0),
    }
    return as_of_report(today, **gift_card_ageing_figures)
