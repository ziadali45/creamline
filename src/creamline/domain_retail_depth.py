"""Loyalty points, promotions, till variance, gift-card liability.

Points are a liability with a tier ladder, moved only by
transactions that validate against the balance they change.
Promotions cannot stack on one product. Till variance beyond a
small tolerance needs words, not just numbers.
"""

from __future__ import annotations

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.guards import require_unique
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of

SILVER_POINTS = 500
GOLD_POINTS = 1000
POINT_VALUE_CENTS = 1
TILL_TOLERANCE_CENTS = 500


def counted_cents(row: Record) -> int:
    """Cash plus card actually counted for one till day."""
    return int(row["cash_cents"] or 0) + int(row["card_cents"] or 0)


def till_variance_cents(row: Record) -> int:
    """Counted minus expected takings; negative is a shortage."""
    return counted_cents(row) - int(row["expected_cents"] or 0)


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
    product = str(values.get("product_name") or "").strip().lower()
    require_unique(
        store,
        "shop_promotion",
        {"status": "active"},
        existing,
        "promotion_overlap",
        f"an active promotion discounting {values.get('product_name') or 'the whole shop'}"
        " in that window",
        where=lambda promo: (
            str(promo["product_name"] or "").strip().lower() == product
            and str(promo["starts_on"]) <= str(values.get("ends_on"))
            and str(values.get("starts_on")) <= str(promo["ends_on"])
        ),
    )


def _till_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    variance = till_variance_cents(values)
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


register("shop_promotion", validate=_promotion_validate, before_transition=_promotion_transition)
register("till_reconciliation", validate=_till_validate)
