"""Affinage depth rules and reports: reservations, panels, caves.

One held reservation per wheel, one active affinage plan per
style. A grading panel is held only once scores exist, a scorer
marks a wheel once per panel, and the panel grade reuses the
grading score bands on the mean across scorers. Cave excursions
report duration and wheels affected by room and cause.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from creamline.declarations import Record
from creamline.domain_grading import GRADE_BANDS
from creamline.errors import ValidationError, conflict
from creamline.guards import require_unique
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    period_report,
    period_rows,
    records_by_code,
)
from creamline.units import date_of


def _int(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _reservation_validate(store: Store, values: Record, existing: Record | None) -> None:
    if str(values.get("collect_by")) <= str(values.get("reserved_on")):
        raise ValidationError(
            "wheel_reservation_window",
            f"collection by {values.get('collect_by')} no later than "
            f"reserving {values.get('reserved_on')}",
        )
    wheel = store.find("cheese_wheel", str(values.get("wheel")))
    if wheel is not None and wheel["status"] in ("sold", "cut", "discarded"):
        raise conflict(
            "wheel_reservation_unavailable",
            f"wheel {wheel['code']!r} is {wheel['status']} and cannot be held",
        )
    require_unique(
        store,
        "wheel_reservation",
        {"wheel": values.get("wheel"), "status": "held"},
        existing,
        "wheel_already_reserved",
        f"a held reservation for wheel {values.get('wheel')!r}",
    )


def _plan_validate(store: Store, values: Record, existing: Record | None) -> None:
    if values.get("status") not in (None, "active"):
        return
    require_unique(
        store,
        "affinage_plan",
        {"style": values.get("style"), "status": "active"},
        existing,
        "affinage_plan_already_active",
        f"an active affinage plan for {values.get('style')!r}",
    )


def _excursion_validate(store: Store, values: Record, existing: Record | None) -> None:
    if str(values.get("ended_on")) < str(values.get("started_on")):
        raise ValidationError(
            "cave_excursion_window",
            f"excursion ended {values.get('ended_on')} before it "
            f"started {values.get('started_on')}",
        )
    room = store.find("aging_room", str(values.get("room")))
    if room is not None and room.get("temperature_mdeg") is not None:
        target = _int(room, "temperature_mdeg")
        if _int(values, "peak_temp_mdeg") <= target:
            raise ValidationError(
                "cave_excursion_not_above_target",
                f"peak {_int(values, 'peak_temp_mdeg')} mdeg never rose above "
                f"room {room['code']!r} target {target} mdeg",
            )


def _panel_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "held":
        return
    scores = [
        row
        for row in store.all_records("panel_score", filters={"panel": record["code"]})
        if row["status"] == "recorded"
    ]
    if not scores:
        raise conflict(
            "grading_panel_no_scores",
            f"panel {record['code']!r} has no scores; a held panel "
            "without marks is a meeting, not a grading",
        )
    scorers = {str(row["scorer"]) for row in scores}
    if len(scorers) < _int(record, "member_count"):
        raise conflict(
            "grading_panel_short_scorers",
            f"panel {record['code']!r} declares {_int(record, 'member_count')} "
            f"members but {len(scorers)} scorer(s) marked",
        )


def _score_validate(store: Store, values: Record) -> None:
    panel = store.find("grading_panel", str(values.get("panel")))
    if panel is not None and panel["status"] == "cancelled":
        raise conflict(
            "panel_score_cancelled_panel",
            f"panel {panel['code']!r} is cancelled; scores cannot be added",
        )
    require_unique(
        store,
        "panel_score",
        {
            "panel": values.get("panel"),
            "wheel": values.get("wheel"),
            "scorer": values.get("scorer"),
            "status": "recorded",
        },
        None,
        "panel_score_duplicate",
        f"a score from {values.get('scorer')!r} for wheel {values.get('wheel')!r} at this panel",
    )


def reservation_register(store: Store, today: date) -> dict[str, object]:
    """Held wheel reservations, deadlines, and deposits at risk."""
    held = [row for row in store.all_records("wheel_reservation") if row["status"] == "held"]
    rows = [
        {
            "reservation": row["code"],
            "wheel": row["wheel"],
            "customer_name": row["customer_name"],
            "collect_by": row["collect_by"],
            "days_left": ((date_of(row["collect_by"]) or today) - today).days,
            "deposit_cents": _int(row, "deposit_cents"),
        }
        for row in sorted(held, key=lambda row: str(row["collect_by"]))
    ]
    expired = [row for row in store.all_records("wheel_reservation") if row["status"] == "expired"]
    return as_of_report(
        today,
        held=len(rows),
        overdue=sum(1 for row in rows if int(str(row["days_left"])) < 0),
        deposits_held_cents=sum(int(str(row["deposit_cents"])) for row in rows),
        deposits_on_expired_cents=sum(_int(row, "deposit_cents") for row in expired),
        register=rows,
    )


def cave_health_report(store: Store, period: str) -> dict[str, object]:
    """Cave excursions in a period by room and cause."""
    excursions = period_rows(
        store, "cave_excursion", "started_on", period, only_statuses=("recorded",)
    )
    rooms = records_by_code(store, "aging_room")
    rows: list[dict[str, object]] = []
    for row in sorted(excursions, key=lambda item: str(item["started_on"])):
        started = date_of(row["started_on"])
        ended = date_of(row["ended_on"])
        room = rooms.get(str(row["room"]))
        rows.append(
            {
                "excursion": row["code"],
                "room": row["room"],
                "started_on": row["started_on"],
                "duration_days": ((ended - started).days + 1) if started and ended else 0,
                "peak_temp_mdeg": _int(row, "peak_temp_mdeg"),
                "degrees_above_target_mdeg": (
                    _int(row, "peak_temp_mdeg") - _int(room, "temperature_mdeg") if room else 0
                ),
                "cause": row["cause"],
                "wheels_affected": _int(row, "wheels_affected"),
            }
        )
    return period_report(
        period,
        excursions=len(rows),
        excursion_days=sum(int(str(row["duration_days"])) for row in rows),
        wheels_affected=sum(int(str(row["wheels_affected"])) for row in rows),
        by_cause=count_by(excursions, "cause"),
        by_room=count_by(excursions, "room"),
        register=rows,
    )


def panel_report(store: Store, panel_code: str) -> dict[str, object]:
    """Per-wheel panel means, scorer spread, and grade band."""
    panel = store.get("grading_panel", panel_code)
    scores = [
        row
        for row in store.all_records("panel_score", filters={"panel": panel_code})
        if row["status"] == "recorded"
    ]
    by_wheel: dict[str, list[Record]] = defaultdict(list)
    for row in scores:
        by_wheel[str(row["wheel"])].append(row)
    wheels: list[dict[str, object]] = []
    for wheel_code, rows in sorted(by_wheel.items()):
        aspect_totals = {
            aspect: sum(_int(row, f"{aspect}_score") for row in rows)
            for aspect in ("appearance", "texture", "flavour")
        }
        marks = len(rows) * 3
        total = sum(aspect_totals.values())
        grade = next(
            (name for threshold, name in GRADE_BANDS if total >= threshold * marks),
            "reject",
        )
        scorer_means = [
            (
                _int(row, "appearance_score")
                + _int(row, "texture_score")
                + _int(row, "flavour_score")
            )
            // 3
            for row in rows
        ]
        wheels.append(
            {
                "wheel": wheel_code,
                "scorers": len(rows),
                "mean_score": total // marks if marks else 0,
                "grade": grade,
                "scorer_spread": max(scorer_means) - min(scorer_means) if scorer_means else 0,
                "aspect_means": {
                    aspect: aspect_totals[aspect] // len(rows) for aspect in aspect_totals
                },
            }
        )
    return {
        "panel": panel_code,
        "panel_on": panel["panel_on"],
        "status": panel["status"],
        "wheels_graded": len(wheels),
        "grades": count_by(wheels, "grade"),
        "wheels": wheels,
    }


register("wheel_reservation", validate=_reservation_validate)
register("affinage_plan", validate=_plan_validate)
register("cave_excursion", validate=_excursion_validate)
register("grading_panel", before_transition=_panel_before_transition)
register("panel_score", validate_create=_score_validate)
