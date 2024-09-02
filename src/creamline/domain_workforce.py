"""Workforce domain rules: training windows and absence overlap.

Training expiry follows completion. Absence windows end on or
after they start, and one person holds no overlapping requested
or approved absences. Summaries surface training expiring soon
and who is away today.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import date_of, days_between

if TYPE_CHECKING:
    from creamline.store import Store


def _training_validate(store: Store, values: Record, existing: Record | None) -> None:
    completed = date_of(values.get("completed_on"))
    expires = date_of(values.get("expires_on"))
    if completed and expires and expires <= completed:
        raise ValidationError(
            "training_window",
            f"training expires {expires} on or before completion {completed}",
        )


def _absence_validate(store: Store, values: Record, existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError("absence_window", f"absence ends {ends} before it starts {starts}")
    rows = store.conn.execute(
        "SELECT code, starts_on, ends_on FROM absences "
        "WHERE staff = ? AND status IN ('requested', 'approved')",
        (values.get("staff"),),
    ).fetchall()
    for code, other_start, other_end in rows:
        if existing is not None and code == existing["code"]:
            continue
        if str(values.get("starts_on")) <= str(other_end) and str(other_start) <= str(
            values.get("ends_on")
        ):
            raise conflict(
                "absence_overlap",
                f"{values.get('staff')!r} already holds absence {code!r} "
                f"{other_start} to {other_end}",
            )


def training_expiring(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Training records expiring inside the window, soonest first."""
    horizon = (today + timedelta(days=within_days)).isoformat()
    rows: list[dict[str, object]] = [
        {
            "code": row["code"],
            "staff": row["staff"],
            "course": row["course"],
            "expires_on": row["expires_on"],
        }
        for row in store.all_records("training_record", filters={"status": "recorded"})
        if row["expires_on"] and today.isoformat() <= str(row["expires_on"]) <= horizon
    ]
    return sorted(rows, key=lambda row: str(row["expires_on"]))


def absence_days(record: Record) -> int:
    """Inclusive length of an absence window in days."""
    starts, ends = date_of(record["starts_on"]), date_of(record["ends_on"])
    if starts is None or ends is None:
        return 0
    return days_between(starts, ends) + 1


def workforce_summary(store: Store, today: date) -> dict[str, object]:
    away = [
        {
            "code": row["code"],
            "staff": row["staff"],
            "kind": row["kind"],
            "starts_on": row["starts_on"],
            "ends_on": row["ends_on"],
            "days": absence_days(row),
        }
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


register("training_record", Hooks(validate=_training_validate))
register("absence", Hooks(validate=_absence_validate))
