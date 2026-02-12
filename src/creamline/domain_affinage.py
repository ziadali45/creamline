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

from creamline.declarations import Record, Value
from creamline.errors import conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import as_of_report, count_by, pick, records_by_code
from creamline.units import date_of, days_between, ratio_bp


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


def _set_wheel_weight(
    store: Store, record: Record, weight: Value, actor: str, action: str, detail: str
) -> None:
    """Point the wheel at its latest weighing weight, audited."""
    store.adjust(
        "cheese_wheel",
        str(record["wheel"]),
        {"current_weight_grams": weight},
        actor,
        action,
        detail,
    )


def _weighing_after_create(store: Store, record: Record, actor: str) -> None:
    _set_wheel_weight(
        store,
        record,
        record["weight_grams"],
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
    _set_wheel_weight(
        store, record, restored, actor, "wheel_weighing_voided", f"restored to {restored}g"
    )


register("cave_reading", validate_create=_cave_reading_validate)
register(
    "rind_defect", validate=_rind_defect_validate, before_transition=_rind_defect_before_transition
)
register(
    "wheel_weighing",
    validate_create=_weighing_validate,
    after_create=_weighing_after_create,
    before_transition=_weighing_before_transition,
)


# Excursion bands around room targets: two degrees, ten humidity
# points. Outside, signed deviation shows direction (warm/dry is a
# different problem from cold/wet), not a bare pass/fail.
TEMPERATURE_TOLERANCE_MDEG = 2000
HUMIDITY_TOLERANCE_BP = 1000


def reading_deviations(reading: Record, room: Record) -> tuple[int, int] | None:
    """Signed deviations from room targets; None when unjudged."""
    if room["temperature_mdeg"] is None or room["humidity_bp"] is None:
        return None
    return (
        int(reading["temperature_mdeg"] or 0) - int(room["temperature_mdeg"]),
        int(reading["humidity_bp"] or 0) - int(room["humidity_bp"]),
    )


def deviations_out_of_band(deviations: tuple[int, int]) -> bool:
    """Whether signed deviations breach either tolerance band."""
    temperature, humidity = deviations
    return abs(temperature) > TEMPERATURE_TOLERANCE_MDEG or abs(humidity) > HUMIDITY_TOLERANCE_BP


def excursion_duration_days(row: Record) -> int:
    """Inclusive excursion days; 0 when undated."""
    started, ended = date_of(row["started_on"]), date_of(row["ended_on"])
    return (ended - started).days + 1 if started and ended else 0


def excursion_degrees_above_target(row: Record, room: Record | None) -> int | None:
    """Peak excess over the room target; ``None`` with no room."""
    if room is None:
        return None
    return int(row["peak_temp_mdeg"] or 0) - int(room["temperature_mdeg"] or 0)


def cave_excursions(store: Store, room_code: str = "") -> dict[str, object]:
    """Recorded cave readings outside their room target bands."""
    rooms = records_by_code(store, "aging_room")
    filters: dict[str, Value] = {"status": "recorded"}
    if room_code:
        store.get("aging_room", room_code)
        filters["room"] = room_code
    excursions: list[dict[str, object]] = []
    checked = 0
    without_targets: set[str] = set()
    for reading in store.all_records("cave_reading", filters=filters):
        room = rooms.get(str(reading["room"]))
        if room is None:
            continue
        deviations = reading_deviations(reading, room)
        if deviations is None:
            without_targets.add(str(room["code"]))
            continue
        checked += 1
        temp_deviation, humidity_deviation = deviations
        if not deviations_out_of_band(deviations):
            continue
        excursions.append(
            {
                **pick(reading, "code", "room", "recorded_on", "source"),
                "temperature_mdeg": reading["temperature_mdeg"],
                "temperature_deviation_mdeg": temp_deviation,
                "humidity_bp": reading["humidity_bp"],
                "humidity_deviation_bp": humidity_deviation,
            }
        )
    excursions.sort(key=lambda row: (str(row["recorded_on"]), str(row["code"])))
    return {
        "readings_checked": checked,
        "excursions": excursions,
        "excursion_count": len(excursions),
        "rooms_without_targets": sorted(without_targets),
    }


def _defect_row(defect: Record, today: date) -> dict[str, object]:
    detected = date_of(defect["detected_on"]) or today
    return {
        **pick(defect, "code", "wheel", "defect_type", "severity", "status"),
        "detected_on": defect["detected_on"],
        "age_days": max(0, days_between(detected, today)),
    }


def defect_register(store: Store, today: date) -> dict[str, object]:
    """Unresolved rind defects by severity and type, oldest first."""
    defects = [d for d in store.all_records("rind_defect") if d["status"] in ("open", "treated")]
    rows = [_defect_row(defect, today) for defect in defects]
    rows.sort(key=lambda row: (-int(str(row["age_days"])), str(row["code"])))
    defect_register_figures: dict[str, object] = {
        "unresolved": rows,
        "unresolved_count": len(rows),
        "by_severity": count_by(defects, "severity"),
        "by_type": count_by(defects, "defect_type"),
        "critical_open": [row["code"] for row in rows if row["severity"] == "critical"],
    }
    return as_of_report(today, **defect_register_figures)


def wheel_weight_curve(store: Store, wheel_code: str) -> dict[str, object]:
    """Moulding weight plus recorded weighings, loss and rate per point.

    Rates are integer grams per day over each interval (negative
    while the wheel dries); a same-day interval reports no rate
    rather than dividing by zero or inventing a daily figure.
    """
    wheel = store.get("cheese_wheel", wheel_code)
    original = int(wheel["weight_grams"] or 0)
    made = date_of(wheel["made_on"])
    points: list[dict[str, object]] = [
        {
            "on": wheel["made_on"],
            "weight_grams": original,
            "loss_bp": 0,
            "grams_per_day": None,
            "source": "moulding",
        }
    ]
    previous_on = made
    previous_weight = original
    for weighing in _recorded_weighings(store, wheel_code):
        weighed = date_of(weighing["weighed_on"])
        weight = int(weighing["weight_grams"] or 0)
        rate: int | None = None
        if weighed is not None and previous_on is not None:
            span = days_between(previous_on, weighed)
            if span > 0:
                rate = (weight - previous_weight) // span
        points.append(
            {
                "on": weighing["weighed_on"],
                "weight_grams": weight,
                "loss_bp": ratio_bp(original - weight, original) if original else 0,
                "grams_per_day": rate,
                "source": weighing["code"],
            }
        )
        previous_on = weighed
        previous_weight = weight
    total_days = days_between(made, previous_on) if made and previous_on else 0
    return {
        "wheel": wheel_code,
        "status": wheel["status"],
        "points": points,
        "point_count": len(points),
        "total_loss_grams": original - previous_weight,
        "total_loss_bp": ratio_bp(original - previous_weight, original) if original else 0,
        "average_grams_per_day": (previous_weight - original) // total_days
        if total_days > 0
        else None,
    }
