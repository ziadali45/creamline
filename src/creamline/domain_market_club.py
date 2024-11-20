"""Cheese-club depth: pauses, credits, substitutions, gift boxes.

Overlapping holds for one subscription are refused so deferred-box
estimates stay honest. Credits are money owed back with a hard
redemption deadline; gift boxes are a liability until claimed.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of

OPEN_END = date(9999, 12, 31)


def _pause_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts is not None and ends is not None and ends < starts:
        raise ValidationError("pause_window", f"pause ends {ends} before it starts {starts}")
    subscription = store.get("subscription", str(values.get("subscription")))
    if subscription["status"] == "cancelled":
        raise conflict(
            "pause_cancelled_subscription",
            f"subscription {subscription['code']!r} is cancelled and cannot be paused",
        )
    if values.get("status") == "void" or starts is None:
        return
    held_until = ends or OPEN_END
    own_code = str(existing["code"]) if existing else ""
    siblings = store.all_records(
        "subscription_pause",
        filters={"subscription": str(values.get("subscription")), "status": "recorded"},
    )
    for other in siblings:
        if str(other["code"]) == own_code:
            continue
        other_start = date_of(other["starts_on"]) or OPEN_END
        other_end = date_of(other["ends_on"]) or OPEN_END
        if starts <= other_end and other_start <= held_until:
            raise conflict(
                "pause_overlap",
                f"pause {other['code']!r} already holds this subscription "
                f"{other_start} to {other_end if other_end != OPEN_END else 'open-ended'}",
            )


def _credit_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    issued, expires = date_of(values.get("issued_on")), date_of(values.get("expires_on"))
    if issued is not None and expires is not None and expires < issued:
        raise ValidationError(
            "credit_window", f"credit expires {expires} before it was issued {issued}"
        )
    subscription = store.get("subscription", str(values.get("subscription")))
    if subscription["status"] == "cancelled" and existing is None:
        raise conflict(
            "credit_cancelled_subscription",
            f"subscription {subscription['code']!r} is cancelled; refund instead of credit",
        )


def _credit_transition(store: Store, record: Record, target: str, actor: str) -> None:
    expires = date_of(record["expires_on"]) or OPEN_END
    if target == "redeemed" and date.today() > expires:
        raise conflict(
            "credit_expired",
            f"credit {record['code']!r} expired {expires}; it can no longer be redeemed",
        )
    if target == "expired" and date.today() <= expires:
        raise conflict(
            "credit_not_expired",
            f"credit {record['code']!r} is redeemable until {expires}",
        )


def _credit_after(store: Store, record: Record, actor: str) -> None:
    if record["status"] == "redeemed" and not record.get("redeemed_on"):
        store.adjust(
            "subscription_credit",
            str(record["code"]),
            {"redeemed_on": date.today().isoformat()},
            actor,
            "credit_redeemed",
            str(record["subscription"]),
        )


def _substitution_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    original = str(values.get("original_product") or "").strip().lower()
    substitute = str(values.get("substitute_product") or "").strip().lower()
    if original and original == substitute:
        raise ValidationError(
            "substitution_same_product",
            "a substitution must pack a different cheese than the one planned",
        )


def _substitution_capacity(store: Store, values: dict[str, Value]) -> None:
    box = store.get("subscription_box", str(values.get("box")))
    already = store.sum_column(
        "box_substitution", "units", filters={"box": str(values.get("box")), "status": "recorded"}
    )
    if already + int(values.get("units") or 0) > int(box["units"] or 0):
        raise conflict(
            "substitution_exceeds_box",
            f"box {box['code']!r} holds {box['units']} units; {already} already substituted",
        )


def _gift_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    starts, expires = date_of(values.get("starts_on")), date_of(values.get("expires_on"))
    if starts is not None and expires is not None and expires <= starts:
        raise ValidationError("gift_window", f"gift expires {expires} no later than {starts}")
    claimed, total = int(values.get("boxes_claimed") or 0), int(values.get("boxes_total") or 0)
    if claimed > total:
        raise conflict("gift_overclaimed", f"{claimed} boxes claimed from a gift of {total}")
    giver = str(values.get("giver_name") or "").strip().lower()
    recipient = str(values.get("recipient_name") or "").strip().lower()
    if giver and giver == recipient:
        raise ValidationError("gift_to_self", "a gift subscription needs a different recipient")


def _gift_transition(store: Store, record: Record, target: str, actor: str) -> None:
    claimed, total = int(record["boxes_claimed"] or 0), int(record["boxes_total"] or 0)
    if target == "completed" and claimed < total:
        raise conflict(
            "gift_incomplete", f"gift {record['code']!r} has {total - claimed} unclaimed boxes"
        )
    expires = date_of(record["expires_on"]) or OPEN_END
    if target == "expired" and date.today() <= expires and claimed < total:
        raise conflict("gift_not_expired", f"gift {record['code']!r} is claimable until {expires}")


register("subscription_pause", validate=_pause_validate)
register(
    "subscription_credit",
    validate=_credit_validate,
    before_transition=_credit_transition,
    after_transition=_credit_after,
)
register(
    "box_substitution", validate=_substitution_validate, validate_create=_substitution_capacity
)
register("gift_subscription", validate=_gift_validate, before_transition=_gift_transition)
