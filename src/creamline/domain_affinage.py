"""Affinage depth rules: cave readings, rind defects, weighings.

Readings are judged against room targets in reports, not refused
at entry — an excursion is a fact to record, not invalid input.
Critical rind defects block readiness (enforced with the wheel
transition in domain_aging). Weighings form a monotonic curve:
backdating is refused, recording moves the wheel current weight,
and voiding restores the previous point on the curve.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of


def _cave_reading_validate(store: Store, values: Record) -> None:
    room = store.find("aging_room", str(values.get("room")))
    if room is not None:
        require_status(room, "active", "room_not_active")
    recorded = date_of(values.get("recorded_on"))
    if recorded is not None and recorded > date.today():
        raise conflict("reading_in_future", f"cave reading dated {recorded} has not happened yet")


def _rind_defect_validate(store: Store, values: Record, existing: Record | None) -> None:
    detected = date_of(values.get("detected_on"))
    resolved = date_of(values.get("resolved_on"))
    if detected is not None and resolved is not None and resolved < detected:
        raise conflict(
            "defect_dates", f"defect resolved {resolved} before it was detected {detected}"
        )
    if existing is not None:
        return
    wheel = store.find("cheese_wheel", str(values.get("wheel")))
    if wheel is not None and wheel["status"] not in ("aging", "ready"):
        raise conflict(
            "wheel_not_aging",
            f"wheel {wheel['code']!r} is {wheel['status']}; rind defects "
            "are recorded while it ages or waits ready",
        )


def _rind_defect_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "resolved" and not record["resolved_on"]:
        store.adjust(
            "rind_defect",
            str(record["code"]),
            {"resolved_on": date.today().isoformat()},
            actor,
            "defect_resolved",
            str(record["defect_type"]),
        )


def _recorded_weighings(store: Store, wheel_code: str) -> list[Record]:
    rows = store.all_records("wheel_weighing", filters={"wheel": wheel_code, "status": "recorded"})
    rows.sort(key=lambda row: (str(row["weighed_on"]), str(row["code"])))
    return rows


def _weighing_validate(store: Store, values: Record) -> None:
    wheel = store.find("cheese_wheel", str(values.get("wheel")))
    if wheel is None:
        return
    require_status(wheel, ("aging", "ready"), "wheel_not_weighable")
    weighed = date_of(values.get("weighed_on"))
    made = date_of(wheel["made_on"])
    if weighed is not None and made is not None and weighed < made:
        raise conflict(
            "weighing_before_made", f"wheel {wheel['code']!r} was made {made}, weighed {weighed}"
        )
    original = int(wheel["weight_grams"] or 0)
    weight = int(values.get("weight_grams") or 0)
    if original and weight > original * 105 // 100:
        raise conflict(
            "weighing_gain_implausible",
            f"weighing {weight}g exceeds moulding weight {original}g by over 5%; "
            "check the scale or the wheel code",
        )
    previous = _recorded_weighings(store, str(wheel["code"]))
    if previous and weighed is not None and str(previous[-1]["weighed_on"]) > weighed.isoformat():
        raise conflict(
            "weighing_backdated",
            f"latest weighing for {wheel['code']!r} is {previous[-1]['weighed_on']}; "
            "a backdated weighing would rewrite the weight curve",
        )


def _weighing_after_create(store: Store, record: Record, actor: str) -> None:
    store.adjust(
        "cheese_wheel",
        str(record["wheel"]),
        {"current_weight_grams": record["weight_grams"]},
        actor,
        "wheel_weighed",
        f"{record['weight_grams']}g on {record['weighed_on']}",
    )


def _weighing_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "void":
        return
    wheel = store.get("cheese_wheel", str(record["wheel"]))
    remaining = [
        row
        for row in _recorded_weighings(store, str(record["wheel"]))
        if row["code"] != record["code"]
    ]
    restored = remaining[-1]["weight_grams"] if remaining else wheel["weight_grams"]
    store.adjust(
        "cheese_wheel",
        str(record["wheel"]),
        {"current_weight_grams": restored},
        actor,
        "wheel_weighing_voided",
        f"restored to {restored}g",
    )


register("cave_reading", validate_create=_cave_reading_validate)
register(
    "rind_defect",
    validate=_rind_defect_validate,
    before_transition=_rind_defect_before_transition,
)
register(
    "wheel_weighing",
    validate_create=_weighing_validate,
    after_create=_weighing_after_create,
    before_transition=_weighing_before_transition,
)
