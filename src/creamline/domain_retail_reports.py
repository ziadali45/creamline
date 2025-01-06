"""Retail reports: loyalty liability, promotions, tills, gift cards.

Points are a liability at one cent each, promotions report the
days they actually ran inside a period, till variance is summed
exactly, and gift-card balances age into expiry buckets so
breakage is estimated from stated dates, not hope.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.domain_retail_depth import POINT_VALUE_CENTS
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, period_bounds, ratio_bp


def loyalty_report(store: Store, today: date) -> dict[str, object]:
    """Members by tier, points liability, recent earn/redeem flow."""
    members = store.all_records("loyalty_member")
    active = [m for m in members if m["status"] == "active"]
    by_tier: dict[str, dict[str, int]] = {}
    for member in active:
        bucket = by_tier.setdefault(str(member["tier"]), {"members": 0, "points": 0})
        bucket["members"] += 1
        bucket["points"] += int(member["points_balance"] or 0)
    since = (today - timedelta(days=30)).isoformat()
    recent = [
        txn
        for txn in store.all_records("loyalty_transaction", filters={"status": "recorded"})
        if str(txn["transacted_on"]) >= since
    ]
    total_points = sum(int(m["points_balance"] or 0) for m in active)
    return {
        "as_of": today.isoformat(),
        "active_members": len(active),
        "by_tier": [{"tier": tier, **totals} for tier, totals in sorted(by_tier.items())],
        "points_outstanding": total_points,
        "points_liability_cents": total_points * POINT_VALUE_CENTS,
        "earned_last_30d": sum(int(t["points"] or 0) for t in recent if t["kind"] == "earn"),
        "redeemed_last_30d": -sum(int(t["points"] or 0) for t in recent if t["kind"] == "redeem"),
        "top_members": [
            pick(m, "code", "name", "tier", "points_balance")
            for m in sorted(active, key=lambda m: -int(m["points_balance"] or 0))[:5]
        ],
    }


def promotion_report(store: Store, period: str) -> dict[str, object]:
    """Promotions overlapping a period, deepest discount first."""
    start, end = period_bounds(period)
    promotions = [
        promo
        for promo in store.all_records("shop_promotion")
        if str(promo["starts_on"]) <= end.isoformat() and str(promo["ends_on"]) >= start.isoformat()
    ]
    rows = [
        {
            **pick(p, "code", "name", "product_name", "starts_on", "ends_on", "status"),
            "discount_bp": int(p["discount_bp"] or 0),
            "minimum_spend_cents": int(p["minimum_spend_cents"] or 0),
            "days_in_period": (
                min(date_of(p["ends_on"]) or end, end)
                - max(date_of(p["starts_on"]) or start, start)
            ).days
            + 1,
        }
        for p in promotions
    ]
    return {
        "period": period,
        "promotions": sorted(rows, key=lambda row: -int(str(row["discount_bp"]))),
        "active_count": sum(1 for p in promotions if p["status"] == "active"),
        "whole_shop_count": sum(1 for p in promotions if not p["product_name"]),
        "deepest_discount_bp": max((int(p["discount_bp"] or 0) for p in promotions), default=0),
    }


def till_report(store: Store, period: str) -> dict[str, object]:
    """Till variance by till and day, unexplained-tolerance breaches."""
    start, end = period_bounds(period)
    rows = [
        row
        for row in store.all_records("till_reconciliation")
        if row["status"] in ("recorded", "approved")
        and start.isoformat() <= str(row["business_on"]) <= end.isoformat()
    ]
    detailed = []
    for row in rows:
        counted = int(row["cash_cents"] or 0) + int(row["card_cents"] or 0)
        variance = counted - int(row["expected_cents"] or 0)
        detailed.append(
            {
                **pick(row, "code", "till", "business_on", "status"),
                "expected_cents": int(row["expected_cents"] or 0),
                "counted_cents": counted,
                "variance_cents": variance,
                "cash_share_bp": ratio_bp(int(row["cash_cents"] or 0), counted) if counted else 0,
            }
        )
    by_till: dict[str, dict[str, int]] = {}
    for row in detailed:
        bucket = by_till.setdefault(
            str(row["till"]), {"days": 0, "expected_cents": 0, "variance_cents": 0}
        )
        bucket["days"] += 1
        bucket["expected_cents"] += int(str(row["expected_cents"]))
        bucket["variance_cents"] += int(str(row["variance_cents"]))
    return {
        "period": period,
        "reconciliations": len(detailed),
        "total_expected_cents": sum(int(str(r["expected_cents"])) for r in detailed),
        "total_variance_cents": sum(int(str(r["variance_cents"])) for r in detailed),
        "largest_shortage_cents": min((int(str(r["variance_cents"])) for r in detailed), default=0),
        "awaiting_approval": sum(1 for r in detailed if r["status"] == "recorded"),
        "by_till": [{"till": till, **totals} for till, totals in sorted(by_till.items())],
        "rows": sorted(detailed, key=lambda row: (str(row["business_on"]), str(row["till"]))),
    }


def gift_card_ageing(store: Store, today: date) -> dict[str, object]:
    """Outstanding gift-card liability by time to expiry."""
    cards = [
        card
        for card in store.all_records("gift_card", filters={"status": "active"})
        if int(card["balance_cents"] or 0) > 0
    ]
    buckets = {"expired": 0, "within_30d": 0, "within_90d": 0, "later": 0, "no_expiry": 0}
    counts = dict.fromkeys(buckets, 0)
    for card in cards:
        expires = date_of(card["expires_on"])
        if expires is None:
            key = "no_expiry"
        elif expires < today:
            key = "expired"
        elif expires <= today + timedelta(days=30):
            key = "within_30d"
        elif expires <= today + timedelta(days=90):
            key = "within_90d"
        else:
            key = "later"
        buckets[key] += int(card["balance_cents"] or 0)
        counts[key] += 1
    sold = store.all_records("gift_card")
    return {
        "as_of": today.isoformat(),
        "active_cards_with_balance": len(cards),
        "liability_cents": sum(buckets.values()),
        "liability_by_expiry_cents": buckets,
        "cards_by_expiry": counts,
        "breakage_cents": buckets["expired"],
        "redeemed_cards": sum(1 for c in sold if c["status"] == "redeemed"),
        "average_balance_cents": (sum(buckets.values()) // len(cards) if cards else 0),
    }
