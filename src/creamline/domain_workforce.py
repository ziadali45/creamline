"""Workforce domain rules: training windows and absence overlap.

Training expiry follows completion. Absence windows end on or
after they start, and one person holds no overlapping requested
or approved absences. Summaries surface training expiring soon
and who is away today.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    due_within,
    grouped_by,
    merged_summary,
    pick,
    sorted_by,
)
from creamline.units import date_of, days_between


def _training_validate(store: Store, values: Record, existing: Record | None) -> None:
    completed = date_of(values.get("completed_on"))
    expires = date_of(values.get("expires_on"))
    if completed and expires and expires <= completed:
        raise ValidationError(
            "training_window", f"training expires {expires} on or before completion {completed}"
        )


def _absence_validate(store: Store, values: Record, existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError("absence_window", f"absence ends {ends} before it starts {starts}")
    rival = store.first_rival(
        "absence",
        {"staff": values.get("staff")},
        existing=existing,
        where=lambda row: (
            row["status"] in ("requested", "approved")
            and str(values.get("starts_on")) <= str(row["ends_on"])
            and str(row["starts_on"]) <= str(values.get("ends_on"))
        ),
    )
    if rival is not None:
        raise conflict(
            "absence_overlap",
            f"{values.get('staff')!r} already holds absence {rival['code']!r} "
            f"{rival['starts_on']} to {rival['ends_on']}",
        )


def training_expiring(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Training records expiring inside the window, soonest first."""
    recorded = store.all_records("training_record", filters={"status": "recorded"})
    workforce_rows: list[dict[str, object]] = [
        pick(row, "code", "staff", "course", "expires_on")
        for row in due_within(recorded, "expires_on", today, within_days)
    ]
    return sorted_by(workforce_rows, "expires_on")


def absence_days(record: Record) -> int:
    """Inclusive length of an absence window in days."""
    starts, ends = date_of(record["starts_on"]), date_of(record["ends_on"])
    if starts is None or ends is None:
        return 0
    return days_between(starts, ends) + 1


def workforce_summary(store: Store, today: date) -> dict[str, object]:
    away = [
        {**pick(row, "code", "staff", "kind", "starts_on", "ends_on"), "days": absence_days(row)}
        for row in store.all_records("absence", filters={"status": "approved"})
        if str(row["starts_on"]) <= today.isoformat() <= str(row["ends_on"])
    ]
    expiring = training_expiring(store, today, 60)
    return merged_summary(
        store,
        {
            "away_today": away,
            "away_count": len(away),
            "training_expiring_60d": expiring,
            "training_expiring_count": len(expiring),
        },
        staff="staff_member",
        training="training_record",
        absences="absence",
    )


register("training_record", validate=_training_validate)

REQUIRED_COURSES = ("Food hygiene", "HACCP awareness", "Manual handling")


def training_matrix(
    store: Store, today: date, required: tuple[str, ...] = REQUIRED_COURSES
) -> dict[str, object]:
    """Per-person training gaps against the required course set.

    A course counts as held when the latest recorded record for
    it has not expired; expired and never-taken are reported
    separately because the fix differs (refresher vs initial).
    Staff who have left are omitted.
    """
    workforce_latest = {
        key: max(workforce_rows, key=lambda r: str(r["completed_on"]))
        for key, workforce_rows in grouped_by(
            store.all_records("training_record", filters={"status": "recorded"}),
            lambda r: f"{r['staff']}|{r['course']}",
        ).items()
    }
    current_staff = [m for m in store.all_records("staff_member") if m["status"] != "left"]

    def matrix_row(member: Record) -> dict[str, object]:
        states = {
            course: (
                "missing"
                if (record := workforce_latest.get(f"{member['code']}|{course}")) is None
                else "expired"
                if record["expires_on"] and str(record["expires_on"]) < today.isoformat()
                else "held"
            )
            for course in required
        }
        workforce_held = [c for c in required if states[c] == "held"]
        expired = [c for c in required if states[c] == "expired"]
        missing = [c for c in required if states[c] == "missing"]
        return {
            "staff": member["code"],
            **pick(member, "name", "role"),
            "held": workforce_held,
            "expired": expired,
            "missing": missing,
            "compliant": not expired and not missing,
        }

    people = [matrix_row(member) for member in current_staff]
    compliant = sum(1 for row in people if row["compliant"])
    people.sort(key=lambda row: str(row["staff"]))
    training_matrix_figures: dict[str, object] = {
        "required_courses": list(required),
        "people": people,
        "compliant_count": compliant,
        "staff_count": len(people),
        "compliance_bp": compliant * 10_000 // len(people) if people else 0,
    }
    return as_of_report(today, **training_matrix_figures)


register("absence", validate=_absence_validate)
