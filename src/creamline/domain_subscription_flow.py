"""Subscription flow: pauses, credit movement, cadence, gifts.

Cohort retention ages subscriptions and box margin prices boxes;
the pause calendar and credit ledger are as-of snapshots. None
states what moved in a period. Pauses are windows, so pause load
is window days clipped to the period, not pauses starting in it:
a pause spanning the month boundary contributes its June days to
June. Credits reconcile as a liability: opening issued balance
plus issued less redeemed less expired less voided against
closing, with every movement dated by its own field -- issued by
``issued_on``, redeemed by ``redeemed_on``, expiry by
``expires_on`` for credits now expired, void beside with no date
to place it, named as the residual it creates.

Cadence is judged at period end: an active subscription whose
``next_box_on`` has passed is overdue by that many days, unless a
recorded pause covers period end, in which case the pause, not
lateness, explains the missing box. Gift subscriptions state
claim pace against their window: boxes claimed against boxes
total, with expiry inside thirty days after period end named.
No cancellation date, pause request date, or credit spend link
is recorded: those figures are ``None`` with basis.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_subscription_sections import (
    cadence_plan_cells,
    credit_cells,
    credit_pressure,
    gift_cells,
    pause_cells,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import count_by, distribution, grouped_by, in_period, ratio_bp_or_none
from creamline.units import WEEKDAYS, date_of, int_field, period_bounds, previous_period

_FLOW_BASIS = {
    "pauses": "recorded pause windows clipped to the period; pause "
    "days are clipped window days, open-ended pauses run to period end",
    "credit_movement": "opening is issued-status value issued before "
    "the period; movements dated issued_on, redeemed_on, expires_on",
    "credit_residual": "closing less opening plus issued less "
    "redeemed less expired; void credits have no void date and "
    "surface here rather than being placed in a period",
    "cadence": "active subscriptions at period end by next_box_on; "
    "overdue unless a recorded pause covers period end",
    "boxes": "subscription boxes packed in the period by status, "
    "with packed value at stated price_cents",
    "gifts": "gift subscriptions overlapping the period; claim pace "
    "is boxes claimed over boxes total as they stand",
    "credit_pressure": "credit issued on or before period end and "
    "still issued, bucketed by expires_on against period end; "
    "redemption lag is redeemed_on less issued_on in whole days",
    "previous": "the same pause-day and credit derivations over the "
    "previous period; deltas are current less previous",
}

_FLOW_GAPS = {
    "cancelled_on": None,
    "pause_requested_on": None,
    "credit_spend_reference": None,
    "gift_claim_dates": None,
    "churn_reason": None,
}


def _clip_days(pause: Record, start: date, end: date) -> int:
    """Pause window days inside the period, zero when disjoint."""
    opens = date_of(pause.get("starts_on")) or end
    closes = date_of(pause.get("ends_on")) or end
    first, last = max(opens, start), min(closes, end)
    return max((last - first).days + 1, 0)


def _pause_section(pauses: list[Record], start: date, end: date) -> dict[str, object]:
    recorded = [pause for pause in pauses if pause["status"] == "recorded"]
    clipped = [(pause, _clip_days(pause, start, end)) for pause in recorded]
    touching = [(pause, days) for pause, days in clipped if days > 0]
    subscription_days: dict[str, int] = {}
    for pause, days in touching:
        holder = str(pause["subscription"])
        subscription_days[holder] = subscription_days.get(holder, 0) + days
    largest_pause_holder = max(
        subscription_days.items(), key=lambda item: (item[1], item[0]), default=None
    )
    total_pause_days = sum(days for _pause, days in touching)
    return {
        "pauses_touching": len(touching),
        "pause_days": sum(days for _pause, days in touching),
        "subscriptions_paused": len({str(pause["subscription"]) for pause, _d in touching}),
        "mean_pause_days": (
            sum(days for _pause, days in touching) // len(touching) if touching else None
        ),
        "clipped_days": distribution(days for _pause, days in touching),
        "open_ended_touching": sum(1 for pause, _days in touching if pause.get("ends_on") is None),
        "starting_in_period": sum(
            1
            for pause, _days in touching
            if start <= (date_of(pause.get("starts_on")) or end) <= end
        ),
        "ending_in_period": sum(
            1
            for pause, _days in touching
            if (closes := date_of(pause.get("ends_on"))) is not None and start <= closes <= end
        ),
        "void_beside": sum(1 for pause in pauses if pause["status"] == "void"),
        "subscription_days": distribution(subscription_days.values()),
        "largest_holder": (
            {
                "subscription": largest_pause_holder[0],
                "pause_days": largest_pause_holder[1],
                "share_bp": ratio_bp_or_none(largest_pause_holder[1], total_pause_days),
            }
            if largest_pause_holder is not None
            else None
        ),
        "by_reason": pause_cells(touching),
    }


def _issued_before(row: Record, start: date) -> bool:
    issued_on = date_of(row.get("issued_on"))
    return issued_on is not None and issued_on < start


def _credit_amount(rows: list[Record]) -> int:
    return sum(int_field(row, "amount_cents") for row in rows)


def _credit_section(
    credits: list[Record], period: str, start: date, end: date
) -> dict[str, object]:
    issued_before = [
        row for row in credits if row["status"] == "issued" and _issued_before(row, start)
    ]
    # Opening liability also carries credits issued before the period
    # that later redeemed or expired inside it; they were owed then.
    carried = [
        row
        for row in credits
        if row["status"] in ("issued", "redeemed", "expired")
        and _issued_before(row, start)
        and not (
            row["status"] == "redeemed"
            and (redeemed_on := date_of(row.get("redeemed_on"))) is not None
            and redeemed_on < start
        )
        and not (
            row["status"] == "expired"
            and (expires_on := date_of(row.get("expires_on"))) is not None
            and expires_on < start
        )
    ]
    issued = in_period([row for row in credits if row["status"] != "void"], "issued_on", period)
    redeemed = in_period(
        [row for row in credits if row["status"] == "redeemed"], "redeemed_on", period
    )
    expired = in_period(
        [row for row in credits if row["status"] == "expired"], "expires_on", period
    )
    closing = [row for row in credits if row["status"] == "issued"]
    opening_cents = _credit_amount(carried)
    expected = (
        opening_cents + _credit_amount(issued) - _credit_amount(redeemed) - _credit_amount(expired)
    )
    closing_cents = _credit_amount(closing)
    return {
        "opening_cents": opening_cents,
        "opening_credits": len(carried),
        "issued_cents": _credit_amount(issued),
        "issued_credits": len(issued),
        "redeemed_cents": _credit_amount(redeemed),
        "redeemed_credits": len(redeemed),
        "expired_cents": _credit_amount(expired),
        "expired_credits": len(expired),
        "expected_closing_cents": expected,
        "closing_cents": closing_cents,
        "residual_cents": closing_cents - expected,
        "reconciles": closing_cents == expected,
        "void_beside_cents": _credit_amount([row for row in credits if row["status"] == "void"]),
        "issued_before_still_open": len(issued_before),
        "by_reason": credit_cells(issued, redeemed, expired),
        "pressure": credit_pressure(closing, redeemed, expired, end),
    }


def _cadence_section(
    subscriptions: list[Record], pauses: list[Record], end: date
) -> dict[str, object]:
    active = [row for row in subscriptions if row["status"] == "active"]
    paused_now = {
        str(pause["subscription"])
        for pause in pauses
        if pause["status"] == "recorded"
        and (opens := date_of(pause.get("starts_on"))) is not None
        and opens <= end
        and ((closes := date_of(pause.get("ends_on"))) is None or closes >= end)
    }
    overdue: list[tuple[Record, int]] = []
    due_soon: list[Record] = []
    for subscription in active:
        next_box = date_of(subscription.get("next_box_on"))
        if next_box is None or str(subscription["code"]) in paused_now:
            continue
        if next_box < end:
            overdue.append((subscription, (end - next_box).days))
        elif next_box <= end + timedelta(days=7):
            due_soon.append(subscription)
    return {
        "active_subscriptions": len(active),
        "paused_at_period_end": len([row for row in active if str(row["code"]) in paused_now]),
        "overdue_codes": sorted(str(row["code"]) for row, _days in overdue),
        "overdue_days": distribution(days for _row, days in overdue),
        "due_within_7d_codes": sorted(str(row["code"]) for row in due_soon),
        "by_status": count_by(subscriptions, "status"),
        "boxes_sent_total": sum(int_field(row, "boxes_sent") for row in subscriptions),
        "by_plan": cadence_plan_cells(
            subscriptions,
            {str(row["code"]) for row, _days in overdue},
            {str(row["code"]) for row in due_soon},
            paused_now,
        ),
    }


def _headline(pauses: list[Record], credits: list[Record], period: str) -> dict[str, object]:
    """Pause days and credit movement for one period."""
    start, end = period_bounds(period)
    pause = _pause_section(pauses, start, end)
    credit = _credit_section(credits, period, start, end)
    return {
        "pause_days": pause["pause_days"],
        "pauses_touching": pause["pauses_touching"],
        "issued_cents": credit["issued_cents"],
        "redeemed_cents": credit["redeemed_cents"],
        "expected_closing_cents": credit["expected_closing_cents"],
    }


def subscription_flow_report(store: Store, period: str) -> dict[str, object]:
    """Pause, credit, cadence, box, and gift flow for one period."""
    start, end = period_bounds(period)
    subscriptions = store.all_records("subscription")
    pauses = store.all_records("subscription_pause")
    credits = store.all_records("subscription_credit")
    boxes = store.all_records("subscription_box")
    gifts = store.all_records("gift_subscription")
    plans = {str(row["code"]): row for row in store.all_records("subscription_plan")}
    packed = in_period(boxes, "packed_on", period)
    headline = _headline(pauses, credits, period)
    previous = _headline(pauses, credits, previous_period(period))
    sections: dict[str, object] = {
        "pauses": _pause_section(pauses, start, end),
        "credits": _credit_section(credits, period, start, end),
        "cadence": _cadence_section(subscriptions, pauses, end),
        "boxes": {
            "packed": len(packed),
            "by_status": count_by(packed, "status"),
            "units": sum(int_field(box, "units") for box in packed),
            "value_cents": sum(int_field(box, "price_cents") for box in packed),
            "subscriptions_served": len({str(box["subscription"]) for box in packed}),
            "repeat_subscriptions": sorted(
                code for code, rows in grouped_by(packed, "subscription").items() if len(rows) >= 2
            ),
            "units_distribution": distribution(int_field(box, "units") for box in packed),
            "price_distribution_cents": distribution(
                int_field(box, "price_cents") for box in packed
            ),
            "value_per_unit_cents": (
                sum(int_field(box, "price_cents") for box in packed)
                // sum(int_field(box, "units") for box in packed)
                if packed and sum(int_field(box, "units") for box in packed)
                else None
            ),
            "served_share_bp": ratio_bp_or_none(
                len({str(box["subscription"]) for box in packed}), len(subscriptions)
            ),
            "by_weekday": count_by(
                packed,
                lambda box: WEEKDAYS[(date_of(box.get("packed_on")) or start).weekday()],
            ),
        },
        "gifts": gift_cells(gifts, plans, start, end),
        "previous": {
            "period": previous_period(period),
            **previous,
            "pause_days_delta": int(str(headline["pause_days"])) - int(str(previous["pause_days"])),
            "issued_delta_cents": int(str(headline["issued_cents"]))
            - int(str(previous["issued_cents"])),
            "closing_delta_cents": int(str(headline["expected_closing_cents"]))
            - int(str(previous["expected_closing_cents"])),
        },
    }
    return analytics_report(period, _FLOW_BASIS, sections, gaps=dict(_FLOW_GAPS))
