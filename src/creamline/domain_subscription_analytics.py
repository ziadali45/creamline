"""Subscription cohort retention and box margin analytics.

Derivations, stated because the schema has gaps. A subscription
carries ``started_on`` but no ``cancelled_on``, so a cancellation
date is proxied by the live churn survey's ``surveyed_on`` when one
exists (the survey follows cancellation, so lifetimes derived from
it are upper bounds) and otherwise by the date part of
``updated_at``, the last write to the row. Box content lines carry
no cost field, so content is valued at the finished lot's
``unit_price_cents``, falling back to the active
subscription-channel price entry for the product: shelf value
packed into the box, not production cost, and margin is box price
over that value. Credits name a subscription, not a box, and gift
subscriptions name no box at all, so credit and gift figures are
allocated exactly as each report states. Fulfilment waves carry no
cost or labour fields, so no wave cost per box is invented.

Every entity is scanned once and joined in memory; no per-row
store reads. All arithmetic is integer cents, basis points, days.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    grouped_by,
    median_of,
    ratio_bp_or_none,
)
from creamline.units import date_of, ratio_bp

CANCELLED_BASIS = (
    "no cancelled_on field: churn survey surveyed_on when a live survey "
    "exists (after cancellation, so lifetimes are upper bounds), else the "
    "date part of updated_at, the last write to the subscription row"
)


def start_month(row: Record) -> str:
    """Cohort key: the YYYY-MM a subscription started in."""
    return str(row["started_on"])[:7]


def monthly_revenue_cents(subscriptions: list[Record], plans: dict[str, Record]) -> int:
    """Active plan prices annualised to 30 days, floored per member."""
    return sum(
        int(plans[str(row["plan"])]["price_cents"] or 0)
        * 30
        // max(1, int(plans[str(row["plan"])]["interval_days"] or 1))
        for row in subscriptions
        if row["status"] == "active" and str(row["plan"]) in plans
    )


def _cancelled_on(row: Record, surveys: dict[str, list[Record]]) -> date | None:
    """Proxied cancellation date; see CANCELLED_BASIS for the rule."""
    if row["status"] != "cancelled":
        return None
    live = surveys.get(str(row["code"]), [])
    if live:
        return date_of(live[0]["surveyed_on"])
    return date_of(str(row["updated_at"])[:10])


def _lifetime_days(row: Record, surveys: dict[str, list[Record]]) -> int | None:
    cancelled = _cancelled_on(row, surveys)
    started = date_of(row["started_on"])
    if cancelled is None or started is None:
        return None
    return (cancelled - started).days


def _cohort_row(
    month: str,
    members: list[Record],
    boxes: dict[str, list[Record]],
    surveys: dict[str, list[Record]],
) -> dict[str, object]:
    statuses = count_by(members, "status")
    member_boxes = [box for row in members for box in boxes.get(str(row["code"]), [])]
    revenue = sum(int(box["price_cents"] or 0) for box in member_boxes)
    cancelled = [row for row in members if row["status"] == "cancelled"]
    lifetimes = [days for row in cancelled if (days := _lifetime_days(row, surveys)) is not None]
    reasons = count_by(
        [survey for row in cancelled for survey in surveys.get(str(row["code"]), [])],
        "reason",
    )
    size = len(members)
    return {
        "cohort": month,
        "members": size,
        "active": statuses.get("active", 0),
        "paused": statuses.get("paused", 0),
        "cancelled": len(cancelled),
        "retention_bp": ratio_bp(size - len(cancelled), size),
        "boxes_sent": len(member_boxes),
        "boxes_per_member_tenths": len(member_boxes) * 10 // size,
        "box_revenue_cents": revenue,
        "revenue_per_member_cents": revenue // size,
        "median_cancelled_lifetime_days": median_of(lifetimes),
        "cancelled_with_survey": sum(1 for row in cancelled if surveys.get(str(row["code"]))),
        "churn_reasons": dict(sorted(reasons.items())),
    }


def _month_before(today: date, back: int) -> str:
    index = today.year * 12 + today.month - 1 - back
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _monthly_churn(
    subscriptions: list[Record], surveys: dict[str, list[Record]], today: date
) -> list[dict[str, object]]:
    """Churn for the last six complete months before today's month.

    Members at month start are those started before the month and
    not proxied-cancelled before it; churn is cancellations proxied
    inside the month over that opening membership.
    """
    rows: list[dict[str, object]] = []
    for back in range(6, 0, -1):
        month = _month_before(today, back)
        opening = f"{month}-01"
        cancelled_in = sum(
            1
            for row in subscriptions
            if (when := _cancelled_on(row, surveys)) is not None and when.isoformat()[:7] == month
        )
        at_start = sum(
            1
            for row in subscriptions
            if str(row["started_on"]) < opening
            and ((when := _cancelled_on(row, surveys)) is None or when.isoformat() >= opening)
        )
        rows.append(
            {
                "month": month,
                "members_at_start": at_start,
                "cancelled_in_month": cancelled_in,
                "churn_bp": ratio_bp_or_none(cancelled_in, at_start),
                "new_starts": sum(1 for row in subscriptions if start_month(row) == month),
            }
        )
    return rows


def cohort_retention_report(store: Store, today: date) -> dict[str, object]:
    """Cohort retention by start month, pause conversion, monthly churn.

    The last twelve start-month cohorts with members are shown;
    older members are counted, not silently dropped. Retention is
    members not cancelled (active or paused) over cohort size. Box
    counts and revenue join subscription_box rows packed on or
    before today at their charged price_cents. A recorded pause
    necessarily predates cancellation (the pause validator refuses
    a cancelled subscription), so paused members split cleanly into
    later-cancelled and still-member.
    """
    subscriptions = store.all_records("subscription")
    boxes = grouped_by(
        store.all_records("subscription_box"),
        "subscription",
        where=lambda box: str(box["packed_on"]) <= today.isoformat(),
    )
    surveys = grouped_by(
        store.all_records("churn_survey"),
        "subscription",
        where=lambda survey: survey["status"] != "void",
    )
    pauses = grouped_by(
        store.all_records("subscription_pause"),
        "subscription",
        where=lambda pause: pause["status"] == "recorded",
    )
    cohorts = grouped_by(subscriptions, start_month)
    months = sorted(cohorts)
    shown = months[-12:]
    paused_members = [row for row in subscriptions if pauses.get(str(row["code"]))]
    paused_cancelled = sum(1 for row in paused_members if row["status"] == "cancelled")
    cancelled_total = sum(1 for row in subscriptions if row["status"] == "cancelled")
    lifetimes = [
        days for row in subscriptions if (days := _lifetime_days(row, surveys)) is not None
    ]
    return as_of_report(
        today,
        cohorts=[_cohort_row(month, cohorts[month], boxes, surveys) for month in shown],
        cohorts_total=len(months),
        members_before_shown_cohorts=sum(len(cohorts[month]) for month in months[:-12]),
        members=len(subscriptions),
        by_status=count_by(subscriptions, "status"),
        retention_bp=ratio_bp_or_none(len(subscriptions) - cancelled_total, len(subscriptions)),
        median_cancelled_lifetime_days=median_of(lifetimes),
        survey_coverage_bp=ratio_bp_or_none(
            sum(1 for row in subscriptions if surveys.get(str(row["code"]))), cancelled_total
        ),
        pause_conversion={
            "paused_members": len(paused_members),
            "paused_then_cancelled": paused_cancelled,
            "paused_still_member": len(paused_members) - paused_cancelled,
            "pause_to_cancel_bp": ratio_bp_or_none(paused_cancelled, len(paused_members)),
        },
        monthly_churn=_monthly_churn(subscriptions, surveys, today),
        cancelled_on_basis=CANCELLED_BASIS,
    )
