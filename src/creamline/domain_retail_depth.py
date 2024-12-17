"""Loyalty points, promotions, till variance, gift-card liability.

Points are a liability with a tier ladder, moved only by
transactions that validate against the balance they change.
Promotions cannot stack on one product. Till variance beyond a
small tolerance needs words, not just numbers.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, period_bounds, ratio_bp

SILVER_POINTS = 500
GOLD_POINTS = 1000
POINT_VALUE_CENTS = 1
TILL_TOLERANCE_CENTS = 500


def tier_for_balance(balance: int) -> str:
    if balance >= GOLD_POINTS:
        return "gold"
    if balance >= SILVER_POINTS:
        return "silver"
    return "bronze"


def _loyalty_validate(store: Store, values: dict[str, Value]) -> None:
    member = store.get("loyalty_member", str(values.get("member")))
    if member["status"] != "active":
        raise conflict(
            "loyalty_member_not_active",
            f"member {member['code']!r} is {member['status']}; points cannot move",
        )
    kind, points = str(values.get("kind")), int(values.get("points") or 0)
    balance = int(member["points_balance"] or 0)
    if kind == "earn":
        expected = int(values.get("spend_cents") or 0) // 100
        if points != expected:
            raise ValidationError(
                "loyalty_earn_rate",
                f"spend of {values.get('spend_cents')} cents earns {expected} "
                f"points at one per 100 cents, not {points}",
            )
    elif kind in ("redeem", "expire"):
        if points >= 0:
            raise ValidationError(
                "loyalty_points_sign", f"a {kind} movement must be negative points"
            )
        if -points > balance:
            raise conflict(
                "loyalty_insufficient_points",
                f"member {member['code']!r} holds {balance} points; cannot {kind} {-points}",
            )
    elif kind == "adjust":
        if points == 0:
            raise ValidationError("loyalty_adjust_zero", "an adjustment must move points")
        if not str(values.get("note") or "").strip():
            raise ValidationError(
                "loyalty_adjust_note", "a points adjustment needs a written reason"
            )
        if balance + points < 0:
            raise conflict(
                "loyalty_insufficient_points",
                f"adjustment of {points} would take member {member['code']!r} below zero",
            )


def _apply_points(store: Store, record: Record, actor: str, direction: int) -> None:
    member = store.get("loyalty_member", str(record["member"]))
    balance = int(member["points_balance"] or 0) + direction * int(record["points"] or 0)
    store.adjust(
        "loyalty_member",
        str(member["code"]),
        {"points_balance": balance, "tier": tier_for_balance(balance)},
        actor,
        "loyalty_points",
        str(record["code"]),
    )


def _loyalty_after_create(store: Store, record: Record, actor: str) -> None:
    _apply_points(store, record, actor, 1)


def _loyalty_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] == "void":
        _apply_points(store, record, actor, -1)


def _promotion_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError(
            "promotion_window", f"promotion ends {ends} before it starts {starts}"
        )
    if values.get("status") != "active":
        return
    own = str(existing["code"]) if existing else ""
    product = str(values.get("product_name") or "").strip().lower()
    rivals = [
        promo
        for promo in store.all_records("shop_promotion", filters={"status": "active"})
        if str(promo["code"]) != own
        and str(promo["product_name"] or "").strip().lower() == product
        and str(promo["starts_on"]) <= str(values.get("ends_on"))
        and str(values.get("starts_on")) <= str(promo["ends_on"])
    ]
    if rivals:
        raise conflict(
            "promotion_overlap",
            f"promotion {rivals[0]['code']!r} already discounts "
            f"{values.get('product_name') or 'the whole shop'} in that window",
        )


def _till_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    counted = int(values.get("cash_cents") or 0) + int(values.get("card_cents") or 0)
    variance = counted - int(values.get("expected_cents") or 0)
    if abs(variance) > TILL_TOLERANCE_CENTS and not str(values.get("notes") or "").strip():
        raise ValidationError(
            "till_variance_unexplained",
            f"till variance of {variance} cents exceeds the "
            f"{TILL_TOLERANCE_CENTS}-cent tolerance; explain it in notes",
        )
    own = str(existing["code"]) if existing else ""
    duplicates = [
        row
        for row in store.all_records(
            "till_reconciliation",
            filters={"till": values.get("till"), "business_on": values.get("business_on")},
        )
        if row["status"] != "void" and str(row["code"]) != own
    ]
    if duplicates:
        raise conflict(
            "till_already_reconciled",
            f"till {values.get('till')!r} already reconciled for "
            f"{values.get('business_on')} as {duplicates[0]['code']!r}",
        )


register(
    "loyalty_transaction",
    validate_create=_loyalty_validate,
    after_create=_loyalty_after_create,
    after_transition=_loyalty_after_transition,
)


def _promotion_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "active":
        _promotion_validate(store, {**record, "status": "active"}, record)


register(
    "shop_promotion",
    validate=_promotion_validate,
    before_transition=_promotion_transition,
)
register("till_reconciliation", validate=_till_validate)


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
