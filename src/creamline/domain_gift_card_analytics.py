"""Gift-card period flow: issuance, redemption, liability movement.

The ageing and liability reports state what stands at a date; this
report states what moved in a period. Cards are judged by
``sold_on``, redemptions by ``redeemed_on``, and expiry by
``expires_on``. Void cards and void redemptions sit beside the
figures, never inside them, and redemptions naming a void or
unknown card are counted apart rather than dropped.

Liability is derived from dates, not read from the balance cache:
a live card's derived balance at a day is its initial value less
recorded redemptions through that day, floored at zero, and a card
whose expiry has passed by that day no longer stands. Movement
reconciles opening plus issued less redeemed less forfeited on
expiry against closing; whatever the dates cannot explain -- a
redemption after expiry, an over-redemption floored at zero, a
status moved without its date -- stays as a named residual, never
forced to zero. The balance cache is checked against the derived
balance separately, so cache drift is visible instead of absorbed.

There is no status-change date, recipient, or customer reference:
purchaser is free text, expiry forfeiture is dated by
``expires_on`` rather than by when the card was moved, and void
timing cannot be placed in a period at all. Those gaps are stated
``None`` with their basis, beside the figures they limit.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_gift_card_sections import (
    card_day,
    denomination_cells,
    expiry_section,
    integrity_section,
    purchaser_cells,
    spent_through,
    till_cells,
    weekday_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    in_period,
    ratio_bp_or_none,
    sorted_codes,
    total_of,
)
from creamline.units import int_field, per_of, period_bounds, previous_period

_GIFT_CARD_BASIS = {
    "issued": "live cards with sold_on in period; void cards beside, never inside",
    "redemptions": "recorded redemptions with redeemed_on in period on live cards, "
    "whatever the card's age; void and void-card redemptions beside",
    "completing": "the redemption whose cumulative recorded spend first reaches "
    "the card's initial value, ordered by redeemed_on then code",
    "movement": "opening derived at the day before the period, closing at period "
    "end; forfeited is stranded value on cards expiring in period, residual is "
    "closing less opening plus issued less redeemed less forfeited",
    "derived_balance": "initial_cents less recorded redemptions through the day, "
    "floored at zero; expired cards do not stand past expires_on, "
    "active cards past expiry still stand until moved",
    "expiry": "live cards with expires_on in period, by the status they now hold; "
    "an active card past expiry still stands in closing liability",
    "integrity": "balance cache against derived balance over all recorded "
    "redemptions; redemptions dated before sale or after expiry named",
    "cells": "denomination by initial value, purchaser and till as stated free "
    "text with unstated apart, weekday of sale and redemption",
    "previous": "the same issued, redemption, and closing derivations over the "
    "previous period; deltas are current less previous",
}

_GIFT_CARD_GAPS = dict.fromkeys(
    (
        "recipient",
        "purchaser_customer",
        "void_timing",
        "expiry_moved_on",
        "card_issue_cost_cents",
        "redemption_channel",
    )
)


def _live(cards: list[Record]) -> list[Record]:
    return [card for card in cards if card["status"] != "void"]


def _derived(card: Record, spends: list[Record], day: date) -> int:
    """Derived balance at a day, floored at zero; expiry removes it."""
    expires = card_day(card, "expires_on")
    if card["status"] == "expired" and expires is not None and expires <= day:
        return 0
    return max(int_field(card, "initial_cents") - spent_through(spends, day), 0)


def _closing_balances(
    live: list[Record], by_card: dict[str, list[Record]], day: date
) -> dict[str, int]:
    """Derived balance per live card sold on or before a day."""
    return {
        str(card["code"]): _derived(card, by_card.get(str(card["code"]), []), day)
        for card in live
        if (card_day(card, "sold_on") or day) <= day
    }


def _ordered(spends: list[Record]) -> list[Record]:
    return sorted(spends, key=lambda row: (str(row["redeemed_on"]), str(row["code"])))


def _completing_codes(live: list[Record], by_card: dict[str, list[Record]]) -> set[str]:
    """Redemption codes whose spend first reaches the initial value."""
    completing: set[str] = set()
    for card in live:
        cumulative = 0
        for spend in _ordered(by_card.get(str(card["code"]), [])):
            before = cumulative
            cumulative += int_field(spend, "amount_cents")
            if before < int_field(card, "initial_cents") <= cumulative:
                completing.add(str(spend["code"]))
    return completing


def _first_spends(by_card: dict[str, list[Record]]) -> dict[str, Record]:
    """Earliest recorded redemption per card, by date then code."""
    return {code: _ordered(spends)[0] for code, spends in by_card.items() if spends}


def _issued_section(issued: list[Record], voided: list[Record]) -> dict[str, object]:
    cents = total_of(issued, "initial_cents")
    return {
        "cards": len(issued),
        "issued_cents": cents,
        "initial_cents": distribution(int_field(card, "initial_cents") for card in issued),
        "by_status": count_by(issued, "status"),
        "with_expiry": sum(1 for card in issued if card_day(card, "expires_on") is not None),
        "without_expiry": sum(1 for card in issued if card_day(card, "expires_on") is None),
        "void_beside_cards": len(voided),
        "void_beside_cents": total_of(voided, "initial_cents"),
        "void_beside_codes": sorted_codes(voided),
    }


def _redemption_section(
    flow: list[Record],
    beside: dict[str, list[Record]],
    cards: dict[str, Record],
    completing: set[str],
    firsts: dict[str, Record],
    period: str,
    issued_cents: int,
) -> dict[str, object]:
    cents = total_of(flow, "amount_cents")
    done = [spend for spend in flow if str(spend["code"]) in completing]
    partial = [spend for spend in flow if str(spend["code"]) not in completing]
    per_card = grouped_by(flow, "card")
    first_here = [
        spend for spend in firsts.values() if str(spend["redeemed_on"]).startswith(period)
    ]
    lags = []
    for spend in first_here:
        card = cards.get(str(spend["card"]))
        sold = card_day(card, "sold_on") if card is not None else None
        spent_on = card_day(spend, "redeemed_on")
        if sold is not None and spent_on is not None:
            lags.append((spent_on - sold).days)
    return {
        "events": len(flow),
        "redeemed_cents": cents,
        "distinct_cards": len(per_card),
        "amount_cents": distribution(int_field(spend, "amount_cents") for spend in flow),
        "mean_per_card_cents": per_of(cents, len(per_card)),
        "completing_events": len(done),
        "completing_cents": total_of(done, "amount_cents"),
        "partial_events": len(partial),
        "partial_cents": total_of(partial, "amount_cents"),
        "first_redemption_cards": len(first_here),
        "first_redemption_lag_days": distribution(lags),
        "repeat_cards": sorted(code for code, rows in per_card.items() if len(rows) >= 2),
        "redeemed_share_of_issued_bp": ratio_bp_or_none(cents, issued_cents),
        "void_beside_events": len(beside["void"]),
        "void_beside_cents": total_of(beside["void"], "amount_cents"),
        "on_void_card_events": len(beside["void_card"]),
        "on_void_card_cents": total_of(beside["void_card"], "amount_cents"),
        "on_unknown_card_events": len(beside["unknown"]),
        "on_unknown_card_cents": total_of(beside["unknown"], "amount_cents"),
    }


def _headline(
    live: list[Record],
    flow: list[Record],
    by_card: dict[str, list[Record]],
    period: str,
) -> dict[str, int]:
    """Issued, redeemed, and closing figures for one period."""
    _gift_card_start, gift_card_end = period_bounds(period)
    issued = in_period(live, "sold_on", period)
    spent = in_period(flow, "redeemed_on", period)
    return {
        "issued_cards": len(issued),
        "issued_cents": total_of(issued, "initial_cents"),
        "redemption_events": len(spent),
        "redeemed_cents": total_of(spent, "amount_cents"),
        "closing_cents": sum(_closing_balances(live, by_card, gift_card_end).values()),
    }


def gift_card_flow_report(store: Store, period: str) -> dict[str, object]:
    """Issuance, redemption, and liability movement for one period."""
    gift_card_start, gift_card_end = period_bounds(period)
    cards = store.all_records("gift_card")
    redemptions = store.all_records("gift_card_redemption")
    live = _live(cards)
    gift_by_code = {str(card["code"]): card for card in cards}
    live_codes = {str(card["code"]) for card in live}
    recorded = [row for row in redemptions if row["status"] == "recorded"]
    on_live = [row for row in recorded if str(row["card"]) in live_codes]
    by_card = grouped_by(on_live, "card")
    issued = in_period(live, "sold_on", period)
    voided = in_period([card for card in cards if card["status"] == "void"], "sold_on", period)
    flow = in_period(on_live, "redeemed_on", period)
    beside = {
        "void": in_period(
            [row for row in redemptions if row["status"] == "void"],
            "redeemed_on",
            period,
        ),
        "void_card": in_period(
            [
                row
                for row in recorded
                if str(row["card"]) in gift_by_code and str(row["card"]) not in live_codes
            ],
            "redeemed_on",
            period,
        ),
        "unknown": in_period(
            [row for row in recorded if str(row["card"]) not in gift_by_code],
            "redeemed_on",
            period,
        ),
    }
    issued_cents = total_of(issued, "initial_cents")
    redeemed_cents = total_of(flow, "amount_cents")
    expiry, forfeited = expiry_section(live, by_card, gift_card_start, gift_card_end)
    opening = sum(_closing_balances(live, by_card, gift_card_start - timedelta(days=1)).values())
    closing_by_card = _closing_balances(live, by_card, gift_card_end)
    closing = sum(closing_by_card.values())
    expected = opening + issued_cents - redeemed_cents - forfeited
    previous = _headline(live, on_live, by_card, previous_period(period))
    gift_card_previous = previous_section(period, previous,
        issued_delta_cents=issued_cents - previous["issued_cents"],
        redeemed_delta_cents=redeemed_cents - previous["redeemed_cents"],
        closing_delta_cents=closing - previous["closing_cents"])  # fmt: skip
    gift_card_sections: dict[str, object] = {
        "issued": _issued_section(issued, voided),
        "redemptions": _redemption_section(
            flow,
            beside,
            gift_by_code,
            _completing_codes(live, by_card),
            _first_spends(by_card),
            period,
            issued_cents,
        ),
        "movement": {
            "opening_cents": opening,
            "issued_cents": issued_cents,
            "redeemed_cents": redeemed_cents,
            "forfeited_cents": forfeited,
            "expected_closing_cents": expected,
            "closing_cents": closing,
            "residual_cents": closing - expected,
            "reconciles": closing == expected,
            "outstanding_cards": sum(1 for cents in closing_by_card.values() if cents > 0),
        },
        "expiry": expiry,
        "integrity": integrity_section(live, on_live, gift_by_code),
        "cells": {
            "denomination": denomination_cells(issued, live, closing_by_card),
            "purchaser": purchaser_cells(issued),
            "till": till_cells(flow),
            "weekday": weekday_cells(issued, flow),
        },
        "previous": gift_card_previous,
    }
    return analytics_report(
        period, _GIFT_CARD_BASIS, gift_card_sections, gaps=dict(_GIFT_CARD_GAPS)
    )
