"""Cheese-club reports: pause calendar, credit ledger, swaps, gifts."""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    period_report,
    period_rows,
    pick,
    records_by_code,
    sum_by,
    total_of,
)
from creamline.units import date_of, ratio_bp


def _deferred_boxes(
    pause: Record,
    subscriptions: dict[str, Record],
    plans: dict[str, Record],
    horizon: date,
) -> int:
    subscription = subscriptions.get(str(pause["subscription"]))
    if subscription is None:
        return 0
    plan = plans.get(str(subscription["plan"]))
    interval = max(1, int(plan["interval_days"] or 1)) if plan else 1
    starts = date_of(pause["starts_on"]) or horizon
    ends = min(date_of(pause["ends_on"]) or horizon, horizon)
    return max(0, (ends - starts).days + 1) // interval


def pause_calendar(store: Store, on: date) -> dict[str, object]:
    """Pauses holding boxes now, starting soon, and boxes deferred."""
    pauses = store.all_records("subscription_pause", filters={"status": "recorded"})
    subscriptions = records_by_code(store, "subscription")
    plans = records_by_code(store, "subscription_plan")
    horizon = on + timedelta(days=90)
    deferred = {
        str(pause["code"]): _deferred_boxes(pause, subscriptions, plans, horizon)
        for pause in pauses
    }
    stamp, soon = on.isoformat(), (on + timedelta(days=30)).isoformat()
    holding = [
        p
        for p in pauses
        if str(p["starts_on"]) <= stamp and (p["ends_on"] is None or str(p["ends_on"]) >= stamp)
    ]
    upcoming = [p for p in pauses if stamp < str(p["starts_on"]) <= soon]
    return {
        "as_of": stamp,
        "holding_now": [
            {
                **pick(p, "code", "subscription", "starts_on", "ends_on", "reason"),
                "deferred_boxes": deferred[str(p["code"])],
            }
            for p in holding
        ],
        "holding_count": len(holding),
        "starting_within_30d": [pick(p, "code", "subscription", "starts_on") for p in upcoming],
        "open_ended_count": sum(1 for p in pauses if p["ends_on"] is None),
        "by_reason": count_by(pauses, "reason"),
        "deferred_boxes_90d": sum(deferred.values()),
    }


def credit_ledger(store: Store, today: date) -> dict[str, object]:
    """Outstanding subscriber credit by reason, with expiry pressure."""
    credits = store.all_records("subscription_credit")
    outstanding = [c for c in credits if c["status"] == "issued"]
    by_reason = sum_by(outstanding, "reason", "amount_cents")
    stamp, soon = today.isoformat(), (today + timedelta(days=30)).isoformat()
    expiring = [
        pick(c, "code", "subscription", "amount_cents", "expires_on")
        for c in outstanding
        if stamp <= str(c["expires_on"]) <= soon
    ]
    overdue = [c for c in outstanding if str(c["expires_on"]) < stamp]
    redeemed = sum(int(c["amount_cents"] or 0) for c in credits if c["status"] == "redeemed")
    issued_total = sum(int(c["amount_cents"] or 0) for c in credits if c["status"] != "void")
    credit_ledger_figures: dict[str, object] = {
        "outstanding_cents": sum(by_reason.values()),
        "outstanding_by_reason_cents": by_reason,
        "outstanding_count": len(outstanding),
        "expiring_within_30d": expiring,
        "expiring_within_30d_cents": sum(int(c["amount_cents"] or 0) for c in expiring),
        "past_expiry_still_issued": len(overdue),
        "past_expiry_cents": sum(int(c["amount_cents"] or 0) for c in overdue),
        "redeemed_cents": redeemed,
        "redemption_rate_bp": ratio_bp(redeemed, issued_total) if issued_total else 0,
    }
    return as_of_report(today, **credit_ledger_figures)


def substitution_report(store: Store, period: str) -> dict[str, object]:
    """What was swapped in boxes packed during a period, and why."""
    boxes = {str(b["code"]) for b in period_rows(store, "subscription_box", "packed_on", period)}
    swaps = [
        swap
        for swap in store.all_records("box_substitution", filters={"status": "recorded"})
        if str(swap["box"]) in boxes
    ]
    units_by_reason = sum_by(swaps, "reason", "units")
    substitute_units = sum_by(swaps, "substitute_product", "units")
    affected = {str(swap["box"]) for swap in swaps}
    ranked = sorted(substitute_units.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    substitution_report_figures: dict[str, object] = {
        "boxes_packed": len(boxes),
        "boxes_with_substitution": len(affected),
        "affected_share_bp": ratio_bp(len(affected), len(boxes)) if boxes else 0,
        "substituted_units": sum(units_by_reason.values()),
        "units_by_reason": units_by_reason,
        "top_substitutes": [{"product": name, "units": units} for name, units in ranked],
    }
    return period_report(period, **substitution_report_figures)


def gift_liability(store: Store, today: date) -> dict[str, object]:
    """Unclaimed gift boxes valued at plan price, split by urgency."""
    plans, scan = records_by_code(store, "subscription_plan"), store.all_records
    gifts = [g for g in scan("gift_subscription") if g["status"] in ("purchased", "active")]
    rows = sorted(
        (_gift_row(gift, plans, today) for gift in gifts),
        key=lambda row: (int(str(row["days_to_expiry"])), str(row["code"])),
    )
    lapsed = scan("gift_subscription", filters={"status": "expired"})
    gift_liability_figures: dict[str, object] = {
        "open_gifts": len(rows),
        "unclaimed_boxes": total_of(rows, "unclaimed_boxes"),
        "liability_cents": total_of(rows, "liability_cents"),
        "expiring_within_30d_cents": sum(
            int(str(row["liability_cents"]))
            for row in rows
            if 0 <= int(str(row["days_to_expiry"])) <= 30
        ),
        "already_past_expiry": sum(1 for row in rows if int(str(row["days_to_expiry"])) < 0),
        "lapsed_gifts": len(lapsed),
        "gifts": rows,
    }
    return as_of_report(today, **gift_liability_figures)


def _gift_row(gift: Record, plans: dict[str, Record], today: date) -> dict[str, object]:
    unclaimed = int(gift["boxes_total"] or 0) - int(gift["boxes_claimed"] or 0)
    plan = plans.get(str(gift["plan"]))
    return {
        **pick(gift, "code", "plan", "recipient_name", "expires_on", "status"),
        "unclaimed_boxes": unclaimed,
        "liability_cents": unclaimed * (int(plan["price_cents"] or 0) if plan else 0),
        "days_to_expiry": ((date_of(gift["expires_on"]) or today) - today).days,
    }
