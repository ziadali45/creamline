"""Subscription fulfilment reports: waves, preferences, churn.

Read side of domain_fulfilment. Boxes, subscriptions, and waves are
scanned once and joined in memory; packed counts on the wave are
the bench's own record and assignment states are reported beside
them so a drift between the two is visible, never hidden.
"""

from __future__ import annotations

from datetime import date

from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    period_report,
    period_rows,
    pick,
    records_by_code,
    sorted_by,
)
from creamline.units import ratio_bp


def wave_report(store: Store, period: str) -> dict[str, object]:
    """Fulfilment waves in a period with assignment state beside counts."""
    waves = period_rows(store, "fulfilment_wave", "wave_on", period)
    assignments = store.all_records("wave_assignment")
    by_wave: dict[str, list[dict[str, object]]] = {}
    for row in assignments:
        by_wave.setdefault(str(row["wave"]), []).append(dict(row))
    rows: list[dict[str, object]] = []
    for wave in waves:
        slots = by_wave.get(str(wave["code"]), [])
        rows.append(
            {
                **pick(
                    wave,
                    "code",
                    "wave_on",
                    "capacity_boxes",
                    "planned_boxes",
                    "packed_boxes",
                    "carrier",
                    "status",
                ),
                "assignments": len(slots),
                "assignments_by_status": count_by(slots, "status"),
                "held": sum(1 for slot in slots if slot["status"] == "held"),
                "bench_utilisation_bp": ratio_bp(
                    int(wave["planned_boxes"] or 0), int(wave["capacity_boxes"] or 1)
                ),
                "packed_bp": ratio_bp(
                    int(wave["packed_boxes"] or 0), int(wave["planned_boxes"] or 1)
                )
                if int(wave["planned_boxes"] or 0)
                else 10000,
            }
        )
    planned = sum(int(str(row["planned_boxes"])) for row in rows)
    packed = sum(int(str(row["packed_boxes"])) for row in rows)
    return period_report(
        period,
        waves=sorted_by(rows, "wave_on"),
        planned_boxes=planned,
        packed_boxes=packed,
        packed_bp=ratio_bp(packed, planned) if planned else 0,
        dispatched=sum(1 for row in rows if row["status"] == "dispatched"),
        partially_dispatched=sum(1 for row in rows if row["status"] == "partially_dispatched"),
        held_assignments=sum(int(str(row["held"])) for row in rows),
    )


def box_content_report(store: Store, box_code: str) -> dict[str, object]:
    """Content lines of one box against its declared unit count."""
    box = store.get("subscription_box", box_code)
    lines = [
        row
        for row in store.all_records("box_content_line", filters={"box": box_code})
        if row["status"] != "removed"
    ]
    units = sum(int(row["units"] or 0) for row in lines)
    return {
        "box": box["code"],
        "subscription": box["subscription"],
        "box_units": box["units"],
        "lines": sorted_by(
            [
                {
                    **pick(
                        row, "code", "product_name", "units", "unit_weight_grams", "lot", "status"
                    ),
                    "line_weight_grams": int(row["units"] or 0)
                    * int(row["unit_weight_grams"] or 0),
                }
                for row in lines
            ],
            "product_name",
        ),
        "accounted_units": units,
        "unaccounted_units": int(box["units"] or 0) - units,
        "total_weight_grams": sum(
            int(row["units"] or 0) * int(row["unit_weight_grams"] or 0) for row in lines
        ),
        "verified_lines": sum(1 for row in lines if row["status"] == "verified"),
        "complete": units == int(box["units"] or 0),
    }


def preference_register(store: Store, today: date) -> dict[str, object]:
    """Active member preferences, counted for the packing bench."""
    subscriptions = records_by_code(store, "subscription")
    rows: list[dict[str, object]] = [
        {
            **pick(row, "code", "subscription", "preference_type", "note", "recorded_on"),
            "customer": subscriptions[str(row["subscription"])]["customer"]
            if str(row["subscription"]) in subscriptions
            else "",
            "subscription_status": subscriptions[str(row["subscription"])]["status"]
            if str(row["subscription"]) in subscriptions
            else "",
        }
        for row in store.all_records("member_preference", filters={"status": "active"})
    ]
    members = {str(row["subscription"]) for row in rows}
    return as_of_report(
        today,
        preferences=sorted_by(rows, "preference_type"),
        by_type=count_by(rows, "preference_type"),
        members_with_preferences=len(members),
        active_subscriptions=sum(1 for row in subscriptions.values() if row["status"] == "active"),
        preferences_on_paused=sum(1 for row in rows if row["subscription_status"] == "paused"),
    )


def churn_report(store: Store, period: str) -> dict[str, object]:
    """Churn surveys in a period: reasons, scores, return intent."""
    surveys = period_rows(store, "churn_survey", "surveyed_on", period, exclude_statuses=("void",))
    subscriptions = records_by_code(store, "subscription")
    cancelled = sum(1 for row in subscriptions.values() if row["status"] == "cancelled")
    scores = [int(row["satisfaction_score"] or 0) for row in surveys]
    return period_report(
        period,
        surveys=len(surveys),
        by_reason=count_by(surveys, "reason"),
        average_satisfaction_x100=sum(scores) * 100 // len(scores) if scores else 0,
        would_return=sum(1 for row in surveys if row["would_return"]),
        would_return_bp=ratio_bp(sum(1 for row in surveys if row["would_return"]), len(surveys))
        if surveys
        else 0,
        reviewed=sum(1 for row in surveys if row["status"] == "reviewed"),
        cancelled_subscriptions=cancelled,
        survey_coverage_bp=ratio_bp(len(surveys), cancelled) if cancelled else 0,
        rows=sorted_by(
            [
                pick(
                    row,
                    "code",
                    "subscription",
                    "surveyed_on",
                    "reason",
                    "satisfaction_score",
                    "would_return",
                    "status",
                )
                for row in surveys
            ],
            "surveyed_on",
        ),
    )


def assignment_board(store: Store, wave_code: str) -> dict[str, object]:
    """One wave's assignments in packing sequence with member state."""
    wave = store.get("fulfilment_wave", wave_code)
    subscriptions = records_by_code(store, "subscription")
    slots = store.all_records("wave_assignment", filters={"wave": wave_code})
    rows: list[dict[str, object]] = [
        {
            **pick(row, "code", "subscription", "box", "sequence", "hold_reason", "status"),
            "customer": subscriptions[str(row["subscription"])]["customer"]
            if str(row["subscription"]) in subscriptions
            else "",
        }
        for row in slots
    ]
    rows.sort(key=lambda row: int(str(row["sequence"])))
    return {
        "wave": wave["code"],
        "wave_on": wave["wave_on"],
        "wave_status": wave["status"],
        "planned_boxes": wave["planned_boxes"],
        "packed_boxes": wave["packed_boxes"],
        "assignments": rows,
        "by_status": count_by(rows, "status"),
        "next_to_pack": next((row["code"] for row in rows if row["status"] == "assigned"), None),
        "held": [row["code"] for row in rows if row["status"] == "held"],
    }
