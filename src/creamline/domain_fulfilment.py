"""Subscription fulfilment rules: box lines, waves, preferences.

A box's content lines account for its units exactly, a wave packs
within bench capacity and dispatches honestly, assignments hold one
live slot per subscription, preferences bind once, and churn is
surveyed only after cancellation. Reports in
domain_fulfilment_reports.
"""

from __future__ import annotations

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of


def _content_line_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    box = store.get("subscription_box", str(values.get("box")))
    siblings = [
        row
        for row in store.all_records("box_content_line", filters={"box": box["code"]})
        if row["status"] != "removed" and (existing is None or row["code"] != existing["code"])
    ]
    product = str(values.get("product_name") or "").strip().lower()
    if any(str(row["product_name"]).strip().lower() == product for row in siblings):
        raise conflict(
            "box_line_product_duplicated",
            f"box {box['code']!r} already holds a {values.get('product_name')} line; "
            "adjust its units instead of packing the product twice",
        )
    packed = sum(int(row["units"] or 0) for row in siblings)
    units = int(values.get("units") or 0)
    if packed + units > int(box["units"] or 0):
        raise ValidationError(
            "box_line_units_exceed_box",
            f"box {box['code']!r} holds {box['units']} units; lines already "
            f"account for {packed} and this line adds {units}",
        )


def _wave_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    capacity = int(values.get("capacity_boxes") or 0)
    planned = int(values.get("planned_boxes") or 0)
    packed = int(values.get("packed_boxes") or 0)
    if planned > capacity:
        raise ValidationError(
            "wave_planned_exceeds_capacity",
            f"planned {planned} boxes over bench capacity {capacity}; "
            "split the wave instead of overloading the bench",
        )
    if packed > planned:
        raise ValidationError(
            "wave_packed_exceeds_planned",
            f"packed {packed} boxes from a plan of {planned}",
        )


def _wave_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    planned = int(record["planned_boxes"] or 0)
    packed = int(record["packed_boxes"] or 0)
    if target == "dispatched" and packed < planned:
        raise conflict(
            "wave_not_fully_packed",
            f"wave packed {packed} of {planned} planned boxes; dispatch it "
            "as partially_dispatched until the rest are packed",
        )
    if target == "partially_dispatched" and packed == 0:
        raise conflict(
            "wave_nothing_packed",
            "no boxes are packed yet; a partial dispatch still ships something",
        )
    if target == "partially_dispatched" and packed >= planned:
        raise conflict(
            "wave_fully_packed",
            f"all {planned} planned boxes are packed; dispatch the wave whole",
        )


def _assignment_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    wave = store.get("fulfilment_wave", str(values.get("wave")))
    if wave["status"] in ("dispatched", "cancelled") and existing is None:
        raise conflict(
            "assignment_to_closed_wave",
            f"wave {wave['code']!r} is {wave['status']}; assignments belong to open waves",
        )
    subscription = store.get("subscription", str(values.get("subscription")))
    if subscription["status"] == "cancelled" and existing is None:
        raise conflict(
            "assignment_cancelled_subscription",
            f"subscription {subscription['code']!r} is cancelled; "
            "no box is packed for a member who left",
        )
    if values.get("status") == "held" and not str(values.get("hold_reason") or "").strip():
        raise ValidationError(
            "assignment_hold_reason_missing", "a held assignment states why it is held"
        )
    if existing is not None:
        return
    siblings = store.all_records("wave_assignment", filters={"wave": wave["code"]})
    if any(
        row["subscription"] == values.get("subscription") and row["status"] != "held"
        for row in siblings
    ):
        raise conflict(
            "assignment_subscription_duplicated",
            f"subscription {subscription['code']!r} already holds a live slot "
            f"in wave {wave['code']!r}",
        )
    if any(int(row["sequence"] or 0) == int(values.get("sequence") or 0) for row in siblings):
        raise conflict(
            "assignment_sequence_taken",
            f"sequence {values.get('sequence')} is already taken in wave {wave['code']!r}",
        )


def _assignment_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "shipped" and not record.get("box"):
        raise ValidationError(
            "assignment_box_missing",
            "name the packed box before shipping the assignment",
        )
    if target == "held" and not str(record.get("hold_reason") or "").strip():
        raise ValidationError(
            "assignment_hold_reason_missing", "record the hold reason before holding"
        )
    if target == "packed":
        wave = store.get("fulfilment_wave", str(record["wave"]))
        if wave["status"] not in ("packing", "partially_dispatched"):
            raise conflict(
                "assignment_wave_not_packing",
                f"wave {wave['code']!r} is {wave['status']}; packing starts "
                "when the wave moves to packing",
            )


def _preference_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    subscription = store.get("subscription", str(values.get("subscription")))
    if subscription["status"] == "cancelled" and existing is None:
        raise conflict(
            "preference_cancelled_subscription",
            f"subscription {subscription['code']!r} is cancelled; preferences "
            "bind live members only",
        )
    if values.get("status") not in (None, "active"):
        return
    rival = first_rival(
        store,
        "member_preference",
        {
            "subscription": values.get("subscription"),
            "preference_type": values.get("preference_type"),
            "status": "active",
        },
        existing,
    )
    if rival is not None:
        raise conflict(
            "preference_already_active",
            f"preference {rival['code']!r} already states "
            f"{values.get('preference_type')} for this member",
        )


def _churn_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    subscription = store.get("subscription", str(values.get("subscription")))
    if subscription["status"] != "cancelled" and existing is None:
        raise conflict(
            "churn_survey_not_cancelled",
            f"subscription {subscription['code']!r} is {subscription['status']}; "
            "churn is surveyed after cancellation, not before",
        )
    surveyed = date_of(values.get("surveyed_on"))
    started = date_of(subscription["started_on"])
    if surveyed and started and surveyed < started:
        raise ValidationError(
            "churn_survey_before_subscription",
            f"surveyed {surveyed} before the subscription started {started}",
        )
    if existing is None:
        rival = first_rival(
            store,
            "churn_survey",
            {"subscription": values.get("subscription")},
            where=lambda row: row["status"] in ("recorded", "reviewed"),
        )
        if rival is not None:
            raise conflict(
                "churn_survey_already_recorded",
                f"survey {rival['code']!r} already asked this member why they left",
            )


register("box_content_line", validate=_content_line_validate)
register("fulfilment_wave", validate=_wave_validate, before_transition=_wave_before_transition)
register(
    "wave_assignment",
    validate=_assignment_validate,
    before_transition=_assignment_before_transition,
)
register("member_preference", validate=_preference_validate)
register("churn_survey", validate=_churn_validate)
