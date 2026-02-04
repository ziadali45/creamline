"""Pause, credit, and gift cells for subscription flow.

Pause reasons are judged on clipped days, not pause count: a
long holiday pause and a short illness pause are different load
even where each is one pause, so reason cells carry both and the
share is of pause days. Credit reasons carry the period
movement per reason -- issued, redeemed, expired -- so a reason
that only redeems in the period still appears. Gift cells state
claim pace and expiry pressure at plan price; a gift whose plan
is unknown carries unclaimed boxes with no value rather than a
guessed price.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import date_of, int_field


def pause_cells(touching: list[tuple[Record, int]]) -> dict[str, object]:
    """Clipped pause days and share by stated reason."""
    total_days = sum(days for _pause, days in touching)
    pause_reason_cells: dict[str, object] = {}
    for reason, pairs in grouped_by([pause for pause, _days in touching], "reason").items():
        codes = {str(pause["code"]) for pause in pairs}
        reason_days = sum(days for pause, days in touching if str(pause["code"]) in codes)
        pause_reason_cells[reason] = {
            "pauses": len(pairs),
            "pause_days": reason_days,
            "share_bp": ratio_bp_or_none(reason_days, total_days),
            "subscriptions": len({str(pause["subscription"]) for pause in pairs}),
        }
    return pause_reason_cells


def _reason_totals(rows: list[Record]) -> dict[str, tuple[int, int]]:
    totals: dict[str, tuple[int, int]] = {}
    for reason, group in grouped_by(rows, "reason").items():
        totals[reason] = (len(group), sum(int_field(row, "amount_cents") for row in group))
    return totals


def credit_cells(
    issued: list[Record], redeemed: list[Record], expired: list[Record]
) -> dict[str, object]:
    """Period credit movement by reason across all three dated flows."""
    movements = {
        "issued": _reason_totals(issued),
        "redeemed": _reason_totals(redeemed),
        "expired": _reason_totals(expired),
    }
    reasons = sorted(set().union(*(totals.keys() for totals in movements.values())))
    credit_reason_cells: dict[str, object] = {}
    for reason in reasons:
        cell: dict[str, object] = {}
        for flow, totals in movements.items():
            count, cents = totals.get(reason, (0, 0))
            cell[f"{flow}_credits"] = count
            cell[f"{flow}_cents"] = cents
        cell["net_cents"] = (
            int(str(cell["issued_cents"]))
            - int(str(cell["redeemed_cents"]))
            - int(str(cell["expired_cents"]))
        )
        credit_reason_cells[reason] = cell
    return credit_reason_cells


def _unclaimed_boxes(gift: Record) -> int:
    return max(int_field(gift, "boxes_total") - int_field(gift, "boxes_claimed"), 0)


def _gift_expiry_count(open_gifts: list[Record], keep: Callable[[date], bool]) -> int:
    return sum(
        1
        for gift in open_gifts
        if (expires := date_of(gift.get("expires_on"))) is not None and keep(expires)
    )


def _gift_overlaps(gift: Record, start: date, end: date) -> bool:
    opens = date_of(gift.get("starts_on")) or end
    closes = date_of(gift.get("expires_on")) or start
    return opens <= end and closes >= start


def gift_cells(
    gifts: list[Record], plans: dict[str, Record], start: date, end: date
) -> dict[str, object]:
    """Claim pace and expiry pressure for gifts overlapping the period."""
    overlapping = [gift for gift in gifts if _gift_overlaps(gift, start, end)]
    open_gifts = [gift for gift in overlapping if gift["status"] in ("purchased", "active")]
    claimed = sum(int_field(gift, "boxes_claimed") for gift in overlapping)
    total = sum(int_field(gift, "boxes_total") for gift in overlapping)
    unclaimed = sum(_unclaimed_boxes(gift) for gift in open_gifts)
    priced = [gift for gift in open_gifts if str(gift.get("plan")) in plans]
    liability = sum(
        _unclaimed_boxes(gift) * int_field(plans[str(gift["plan"])], "price_cents")
        for gift in priced
    )
    gift_horizon = end + timedelta(days=30)
    expiring = [
        gift
        for gift in open_gifts
        if (expires := date_of(gift.get("expires_on"))) is not None
        and end < expires <= gift_horizon
    ]
    fully_claimed = [
        gift
        for gift in overlapping
        if int_field(gift, "boxes_total") > 0
        and int_field(gift, "boxes_claimed") >= int_field(gift, "boxes_total")
    ]
    untouched = [gift for gift in open_gifts if int_field(gift, "boxes_claimed") == 0]
    by_plan: dict[str, object] = {}
    for plan_code, rows in grouped_by(overlapping, "plan").items():
        plan_claimed = sum(int_field(row, "boxes_claimed") for row in rows)
        plan_total = sum(int_field(row, "boxes_total") for row in rows)
        by_plan[plan_code] = {
            "gifts": len(rows),
            "boxes_claimed": plan_claimed,
            "boxes_total": plan_total,
            "claim_pace_bp": ratio_bp_or_none(plan_claimed, plan_total),
        }
    return {
        "overlapping": len(overlapping),
        "open_gifts": len(open_gifts),
        "boxes_claimed": claimed,
        "boxes_total": total,
        "claim_pace_bp": ratio_bp_or_none(claimed, total),
        "unclaimed_boxes_open": unclaimed,
        "unclaimed_value_cents": liability,
        "open_without_plan_price": len(open_gifts) - len(priced),
        "expiring_within_30d_codes": sorted(str(gift["code"]) for gift in expiring),
        "fully_claimed_codes": sorted(str(gift["code"]) for gift in fully_claimed),
        "untouched_codes": sorted(str(gift["code"]) for gift in untouched),
        "by_plan": by_plan,
        "by_status": count_by(overlapping, "status"),
        "expiry_buckets": {
            "at_or_before_period_end": _gift_expiry_count(
                open_gifts, lambda expires: expires <= end
            ),
            "within_30d_after_period_end": len(expiring),
            "later_than_30d": _gift_expiry_count(
                open_gifts, lambda expires: expires > gift_horizon
            ),
        },
        "claim_pace_distribution_bp": distribution(
            pace
            for gift in overlapping
            if (
                pace := ratio_bp_or_none(
                    int_field(gift, "boxes_claimed"), int_field(gift, "boxes_total")
                )
            )
            is not None
        ),
        "unclaimed_distribution": distribution(_unclaimed_boxes(gift) for gift in open_gifts),
    }


def _credit_bucket(rows: list[Record]) -> dict[str, object]:
    return {
        "credits": len(rows),
        "cents": sum(int_field(row, "amount_cents") for row in rows),
        "codes": sorted(str(row["code"]) for row in rows),
    }


def credit_pressure(
    closing: list[Record], redeemed: list[Record], expired: list[Record], end: date
) -> dict[str, object]:
    """Expiry pressure and holding age of credit open at period end.

    Only credits issued on or before period end can be pressure at
    period end; a credit issued later belongs to a later period
    even though its current status is already ``issued``. Expiry
    is the last redeemable day, so a credit expiring on period
    end is soon, not past. Redemption lag and expiry wait are
    whole days between the stated dates.
    """
    open_at_end = [
        row
        for row in closing
        if (issued_on := date_of(row.get("issued_on"))) is not None and issued_on <= end
    ]
    credit_horizon = end + timedelta(days=30)

    def expiring_between(first: date | None, last: date | None) -> list[Record]:
        return [
            row
            for row in open_at_end
            if (expires_on := date_of(row.get("expires_on"))) is not None
            and (first is None or expires_on >= first)
            and (last is None or expires_on <= last)
        ]

    past = expiring_between(None, end - timedelta(days=1))
    soon = expiring_between(end, credit_horizon)
    later = expiring_between(credit_horizon + timedelta(days=1), None)
    holder_cents: dict[str, int] = {}
    for row in open_at_end:
        holder = str(row["subscription"])
        holder_cents[holder] = holder_cents.get(holder, 0) + int_field(row, "amount_cents")
    largest_holder = max(holder_cents.items(), key=lambda item: (item[1], item[0]), default=None)
    open_cents = sum(holder_cents.values())
    return {
        "open_at_period_end": _credit_bucket(open_at_end),
        "past_expiry_still_issued": _credit_bucket(past),
        "expiring_within_30d": _credit_bucket(soon),
        "expiring_later": _credit_bucket(later),
        "age_days": distribution(
            (end - issued_on).days
            for row in open_at_end
            if (issued_on := date_of(row.get("issued_on"))) is not None
        ),
        "redemption_lag_days": distribution(
            (redeemed_on - issued_on).days
            for row in redeemed
            if (issued_on := date_of(row.get("issued_on"))) is not None
            and (redeemed_on := date_of(row.get("redeemed_on"))) is not None
        ),
        "expiry_wait_days": distribution(
            (expires_on - issued_on).days
            for row in expired
            if (issued_on := date_of(row.get("issued_on"))) is not None
            and (expires_on := date_of(row.get("expires_on"))) is not None
        ),
        "largest_holder": (
            {
                "subscription": largest_holder[0],
                "cents": largest_holder[1],
                "share_bp": ratio_bp_or_none(largest_holder[1], open_cents),
            }
            if largest_holder is not None
            else None
        ),
    }


def cadence_plan_cells(
    subscriptions: list[Record],
    overdue_codes: set[str],
    due_codes: set[str],
    paused_codes: set[str],
) -> dict[str, object]:
    """Cadence pressure by plan, judged with the section's code sets."""
    plan_cells: dict[str, object] = {}
    for plan_code, rows in grouped_by(subscriptions, "plan").items():
        active_rows = [row for row in rows if row["status"] == "active"]
        overdue_rows = [row for row in rows if str(row["code"]) in overdue_codes]
        plan_cells[plan_code] = {
            "subscriptions": len(rows),
            "by_status": count_by(rows, "status"),
            "active": len(active_rows),
            "overdue": len(overdue_rows),
            "overdue_share_bp": ratio_bp_or_none(len(overdue_rows), len(active_rows)),
            "due_within_7d": sum(1 for row in rows if str(row["code"]) in due_codes),
            "paused_at_period_end": sum(1 for row in rows if str(row["code"]) in paused_codes),
            "boxes_sent": sum(int_field(row, "boxes_sent") for row in rows),
        }
    return plan_cells
