"""Cheese-club reports: pause calendar, credit ledger, swaps, gifts."""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, period_bounds, ratio_bp


def _deferred_boxes(store: Store, pause: Record, horizon: date) -> int:
    subscription = store.find("subscription", str(pause["subscription"]))
    if subscription is None:
        return 0
    plan = store.find("subscription_plan", str(subscription["plan"]))
    interval = max(1, int(plan["interval_days"] or 1)) if plan else 1
    starts = date_of(pause["starts_on"]) or horizon
    ends = min(date_of(pause["ends_on"]) or horizon, horizon)
    held_days = max(0, (ends - starts).days + 1)
    return held_days // interval


def pause_calendar(store: Store, on: date) -> dict[str, object]:
    """Pauses holding boxes now, starting soon, and boxes deferred."""
    pauses = store.all_records("subscription_pause", filters={"status": "recorded"})
    horizon = on + timedelta(days=90)
    holding = [
        pause
        for pause in pauses
        if str(pause["starts_on"]) <= on.isoformat()
        and (pause["ends_on"] is None or str(pause["ends_on"]) >= on.isoformat())
    ]
    upcoming = [
        pause
        for pause in pauses
        if on.isoformat() < str(pause["starts_on"]) <= (on + timedelta(days=30)).isoformat()
    ]
    by_reason: dict[str, int] = {}
    for pause in pauses:
        by_reason[str(pause["reason"])] = by_reason.get(str(pause["reason"]), 0) + 1
    return {
        "as_of": on.isoformat(),
        "holding_now": [
            {
                **pick(p, "code", "subscription", "starts_on", "ends_on", "reason"),
                "deferred_boxes": _deferred_boxes(store, p, horizon),
            }
            for p in holding
        ],
        "holding_count": len(holding),
        "starting_within_30d": [pick(p, "code", "subscription", "starts_on") for p in upcoming],
        "open_ended_count": sum(1 for p in pauses if p["ends_on"] is None),
        "by_reason": by_reason,
        "deferred_boxes_90d": sum(_deferred_boxes(store, p, horizon) for p in pauses),
    }


def credit_ledger(store: Store, today: date) -> dict[str, object]:
    """Outstanding subscriber credit by reason, with expiry pressure."""
    credits = store.all_records("subscription_credit")
    outstanding = [c for c in credits if c["status"] == "issued"]
    by_reason: dict[str, int] = {}
    for credit in outstanding:
        reason = str(credit["reason"])
        by_reason[reason] = by_reason.get(reason, 0) + int(credit["amount_cents"] or 0)
    soon = (today + timedelta(days=30)).isoformat()
    expiring = [
        pick(c, "code", "subscription", "amount_cents", "expires_on")
        for c in outstanding
        if today.isoformat() <= str(c["expires_on"]) <= soon
    ]
    overdue = [c for c in outstanding if str(c["expires_on"]) < today.isoformat()]
    redeemed = sum(int(c["amount_cents"] or 0) for c in credits if c["status"] == "redeemed")
    issued_total = sum(int(c["amount_cents"] or 0) for c in credits if c["status"] != "void")
    return {
        "as_of": today.isoformat(),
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


def substitution_report(store: Store, period: str) -> dict[str, object]:
    """What was swapped in boxes packed during a period, and why."""
    start, end = period_bounds(period)
    boxes = {
        str(box["code"]): box
        for box in store.all_records("subscription_box")
        if start.isoformat() <= str(box["packed_on"]) <= end.isoformat()
    }
    swaps = [
        swap
        for swap in store.all_records("box_substitution", filters={"status": "recorded"})
        if str(swap["box"]) in boxes
    ]
    units_by_reason: dict[str, int] = {}
    substitute_units: dict[str, int] = {}
    for swap in swaps:
        units_by_reason[str(swap["reason"])] = units_by_reason.get(str(swap["reason"]), 0) + int(
            swap["units"] or 0
        )
        name = str(swap["substitute_product"])
        substitute_units[name] = substitute_units.get(name, 0) + int(swap["units"] or 0)
    affected = {str(swap["box"]) for swap in swaps}
    return {
        "period": period,
        "boxes_packed": len(boxes),
        "boxes_with_substitution": len(affected),
        "affected_share_bp": ratio_bp(len(affected), len(boxes)) if boxes else 0,
        "substituted_units": sum(units_by_reason.values()),
        "units_by_reason": units_by_reason,
        "top_substitutes": [
            {"product": name, "units": units}
            for name, units in sorted(substitute_units.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
        ],
    }


def gift_liability(store: Store, today: date) -> dict[str, object]:
    """Unclaimed gift boxes valued at plan price, split by urgency."""
    plans = {str(p["code"]): p for p in store.all_records("subscription_plan")}
    gifts = [
        gift
        for gift in store.all_records("gift_subscription")
        if gift["status"] in ("purchased", "active")
    ]
    keyed: list[tuple[int, str, dict[str, object]]] = []
    for gift in gifts:
        unclaimed = int(gift["boxes_total"] or 0) - int(gift["boxes_claimed"] or 0)
        plan = plans.get(str(gift["plan"]))
        liability = unclaimed * (int(plan["price_cents"] or 0) if plan else 0)
        days = ((date_of(gift["expires_on"]) or today) - today).days
        row: dict[str, object] = {
            **pick(gift, "code", "plan", "recipient_name", "expires_on", "status"),
            "unclaimed_boxes": unclaimed,
            "liability_cents": liability,
            "days_to_expiry": days,
        }
        keyed.append((days, str(gift["code"]), row))
    keyed.sort(key=lambda item: (item[0], item[1]))
    lapsed = store.all_records("gift_subscription", filters={"status": "expired"})
    return {
        "as_of": today.isoformat(),
        "open_gifts": len(keyed),
        "unclaimed_boxes": sum(int(row["unclaimed_boxes"]) for _, _, row in keyed),  # type: ignore[call-overload]
        "liability_cents": sum(int(row["liability_cents"]) for _, _, row in keyed),  # type: ignore[call-overload]
        "expiring_within_30d_cents": sum(
            int(row["liability_cents"])  # type: ignore[call-overload]
            for days, _, row in keyed
            if 0 <= days <= 30
        ),
        "already_past_expiry": sum(1 for days, _, _ in keyed if days < 0),
        "lapsed_gifts": len(lapsed),
        "gifts": [row for _, _, row in keyed],
    }
