"""Affinage depth rules and reports: reservations, panels, caves.

One held reservation per wheel, one active affinage plan per
style. A grading panel is held only once scores exist, a scorer
marks a wheel once per panel, and the panel grade reuses the
grading score bands on the mean across scorers. Cave excursions
report duration and wheels affected by room and cause.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_affinage import excursion_degrees_above_target, excursion_duration_days
from creamline.domain_grading import GRADE_BANDS
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    grouped_by,
    period_report,
    period_rows,
    pick,
    records_by_code,
)
from creamline.units import date_of, int_field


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
    store.require_unique(
        "wheel_reservation",
        {"wheel": values.get("wheel"), "status": "held"},
        "wheel_already_reserved",
        f"a held reservation for wheel {values.get('wheel')!r}",
        existing=existing,
    )


def _plan_validate(store: Store, values: Record, existing: Record | None) -> None:
    if values.get("status") not in (None, "active"):
        return
    store.require_unique(
        "affinage_plan",
        {"style": values.get("style"), "status": "active"},
        "affinage_plan_already_active",
        f"an active affinage plan for {values.get('style')!r}",
        existing=existing,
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
        target = int_field(room, "temperature_mdeg")
        if int_field(values, "peak_temp_mdeg") <= target:
            raise ValidationError(
                "cave_excursion_not_above_target",
                f"peak {int_field(values, 'peak_temp_mdeg')} mdeg never rose above "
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
    if len(scorers) < int_field(record, "member_count"):
        raise conflict(
            "grading_panel_short_scorers",
            f"panel {record['code']!r} declares {int_field(record, 'member_count')} "
            f"members but {len(scorers)} scorer(s) marked",
        )


def _score_validate(store: Store, values: Record) -> None:
    panel = store.find("grading_panel", str(values.get("panel")))
    if panel is not None and panel["status"] == "cancelled":
        raise conflict(
            "panel_score_cancelled_panel",
            f"panel {panel['code']!r} is cancelled; scores cannot be added",
        )
    store.require_unique(
        "panel_score",
        {
            "panel": values.get("panel"),
            "wheel": values.get("wheel"),
            "scorer": values.get("scorer"),
            "status": "recorded",
        },
        "panel_score_duplicate",
        f"a score from {values.get('scorer')!r} for wheel {values.get('wheel')!r} at this panel",
    )


def reservation_register(store: Store, today: date) -> dict[str, object]:
    """Held wheel reservations, deadlines, and deposits at risk."""
    held = [row for row in store.all_records("wheel_reservation") if row["status"] == "held"]
    rows = [
        {
            "reservation": row["code"],
            **pick(row, "wheel", "customer_name", "collect_by"),
            "days_left": ((date_of(row["collect_by"]) or today) - today).days,
            "deposit_cents": int_field(row, "deposit_cents"),
        }
        for row in sorted(held, key=lambda row: str(row["collect_by"]))
    ]
    expired = [row for row in store.all_records("wheel_reservation") if row["status"] == "expired"]
    reservation_register_figures: dict[str, object] = {
        "held": len(rows),
        "overdue": sum(1 for row in rows if int(str(row["days_left"])) < 0),
        "deposits_held_cents": sum(int(str(row["deposit_cents"])) for row in rows),
        "deposits_on_expired_cents": sum(int_field(row, "deposit_cents") for row in expired),
        "register": rows,
    }
    return as_of_report(today, **reservation_register_figures)


def _excursion_row(row: Record, room: Record | None) -> dict[str, object]:
    return {
        "excursion": row["code"],
        **pick(row, "room", "started_on"),
        "duration_days": excursion_duration_days(row),
        "peak_temp_mdeg": int_field(row, "peak_temp_mdeg"),
        "degrees_above_target_mdeg": excursion_degrees_above_target(row, room) or 0,
        "cause": row["cause"],
        "wheels_affected": int_field(row, "wheels_affected"),
    }


def cave_health_report(store: Store, period: str) -> dict[str, object]:
    """Cave excursions in a period by room and cause."""
    excursions = period_rows(
        store, "cave_excursion", "started_on", period, only_statuses=("recorded",)
    )
    rooms = records_by_code(store, "aging_room")
    ordered = sorted(excursions, key=lambda item: str(item["started_on"]))
    rows = [_excursion_row(row, rooms.get(str(row["room"]))) for row in ordered]
    cave_health_report_figures: dict[str, object] = {
        "excursions": len(rows),
        "excursion_days": sum(int(str(row["duration_days"])) for row in rows),
        "wheels_affected": sum(int(str(row["wheels_affected"])) for row in rows),
        "by_cause": count_by(excursions, "cause"),
        "by_room": count_by(excursions, "room"),
        "register": rows,
    }
    return period_report(period, **cave_health_report_figures)


def panel_report(store: Store, panel_code: str) -> dict[str, object]:
    """Per-wheel panel means, scorer spread, and grade band."""
    panel = store.get("grading_panel", panel_code)
    scores = [
        row
        for row in store.all_records("panel_score", filters={"panel": panel_code})
        if row["status"] == "recorded"
    ]
    by_wheel = grouped_by(scores, "wheel")
    wheels: list[dict[str, object]] = []
    for wheel_code, rows in sorted(by_wheel.items()):
        aspect_totals = {
            aspect: sum(int_field(row, f"{aspect}_score") for row in rows)
            for aspect in ("appearance", "texture", "flavour")
        }
        marks = len(rows) * 3
        total = sum(aspect_totals.values())
        grade = next(
            (name for threshold, name in GRADE_BANDS if total >= threshold * marks), "reject"
        )
        scorer_means = [
            (
                int_field(row, "appearance_score")
                + int_field(row, "texture_score")
                + int_field(row, "flavour_score")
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
        **pick(panel, "panel_on", "status"),
        "wheels_graded": len(wheels),
        "grades": count_by(wheels, "grade"),
        "wheels": wheels,
    }


register("wheel_reservation", validate=_reservation_validate)
register("affinage_plan", validate=_plan_validate)
register("cave_excursion", validate=_excursion_validate)
register("grading_panel", before_transition=_panel_before_transition)
register("panel_score", validate_create=_score_validate)
