"""Gift-card flow sections: cells, expiry cohort, and integrity.

Expiry and integrity sections sit here with the cells because all
three are pure builders over held rows; ``domain_gift_card_analytics``
owns the scans, cohorts, movement reconciliation, and envelope.

Pure groupings of held rows from ``domain_gift_card_analytics``: the
issued cohort, the period redemption flow, and closing balances by
card code. Purchaser and till reference are free text, so unstated
rows are counted apart rather than grouped as a name; a stated name
is reported exactly as written, never merged across spellings.
Denomination bands judge the card's initial value, so a card stays
in its band as its balance falls. Weekday cells cover all seven
days in week order, zeroes stated, so a quiet day is visible.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import (
    cells_of,
    count_by,
    grouped_by,
    ratio_bp_or_none,
    repeat_names,
    sorted_codes,
    top_of,
    total_of,
)
from creamline.units import WEEKDAYS, date_of, int_field, per_of

# Initial-value bands in cents; the last band is open-ended.
BANDS: tuple[tuple[int | None, str], ...] = (
    (2_500, "up_to_2500"),
    (5_000, "2501_5000"),
    (10_000, "5001_10000"),
    (None, "over_10000"),
)


def band_of(initial_cents: int) -> str:
    """Denomination band for one card's initial value."""
    for limit, label in BANDS:
        if limit is None or initial_cents <= limit:
            return label
    raise AssertionError("open-ended band always matches")


def _stated(row: Record, field: str) -> str | None:
    """Free-text field as stated, or None when blank or missing."""
    text = str(row.get(field) or "").strip()
    return text or None


def card_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))


def spent_through(spends: list[Record], day: date) -> int:
    """Recorded redemption cents for one card through a day."""
    return sum(
        int_field(spend, "amount_cents")
        for spend in spends
        if (card_day(spend, "redeemed_on") or day) <= day
    )


def _share_cell(
    rows: list[Record], field: str, whole: int, count_key: str, cents_key: str
) -> dict[str, object]:
    """Count, cents, share, and mean for one grouped cell."""
    cents = total_of(rows, field)
    return {
        count_key: len(rows),
        cents_key: cents,
        "share_bp": ratio_bp_or_none(cents, whole),
        "mean_cents": per_of(cents, len(rows)),
    }


def denomination_cells(
    issued: list[Record], live: list[Record], closing: dict[str, int]
) -> dict[str, object]:
    """Issued and outstanding figures per initial-value band.

    Outstanding reads every live card's closing balance in its band,
    not only the issued cohort, so old cards still holding value sit
    beside the period's sales in the same band.
    """
    issued_cents = total_of(issued, "initial_cents")
    by_band = grouped_by(issued, lambda row: band_of(int_field(row, "initial_cents")))
    gift_held = grouped_by(
        [row for row in live if closing.get(str(row["code"]), 0) > 0],
        lambda row: band_of(int_field(row, "initial_cents")),
    )
    gift_cells: dict[str, object] = {}
    for _limit, label in BANDS:
        rows = by_band.get(label, [])
        standing = gift_held.get(label, [])
        gift_cells[label] = {
            **_share_cell(rows, "initial_cents", issued_cents, "cards", "issued_cents"),
            "outstanding_cards": len(standing),
            "outstanding_cents": sum(closing[str(row["code"])] for row in standing),
        }
    return gift_cells


def purchaser_cells(issued: list[Record]) -> dict[str, object]:
    """Issued cohort by stated purchaser, unstated counted apart."""
    stated = [row for row in issued if _stated(row, "purchaser") is not None]
    unstated = [row for row in issued if _stated(row, "purchaser") is None]
    issued_cents = total_of(issued, "initial_cents")
    groups = grouped_by(stated, lambda row: str(_stated(row, "purchaser")))
    gift_totals = {name: total_of(rows, "initial_cents") for name, rows in groups.items()}
    gift_counts = {name: len(rows) for name, rows in groups.items()}
    return {
        "stated_purchasers": len(groups),
        "repeat_purchasers": repeat_names(gift_counts),
        "top_purchaser": top_of(gift_totals, issued_cents, "issued_cents"),
        "unstated_cards": len(unstated),
        "unstated_cents": total_of(unstated, "initial_cents"),
        "by_purchaser": cells_of(
            groups,
            lambda rows: _share_cell(rows, "initial_cents", issued_cents, "cards", "issued_cents"),
        ),
    }


def till_cells(redemptions: list[Record]) -> dict[str, object]:
    """Period redemption flow by stated till, unstated counted apart."""
    stated = [row for row in redemptions if _stated(row, "till_reference") is not None]
    unstated = [row for row in redemptions if _stated(row, "till_reference") is None]
    flow_cents = total_of(redemptions, "amount_cents")
    groups = grouped_by(stated, lambda row: str(_stated(row, "till_reference")))
    gift_totals = {name: total_of(rows, "amount_cents") for name, rows in groups.items()}
    return {
        "stated_tills": len(groups),
        "top_till": top_of(gift_totals, flow_cents, "redeemed_cents"),
        "unstated_events": len(unstated),
        "unstated_cents": total_of(unstated, "amount_cents"),
        "by_till": cells_of(
            groups,
            lambda rows: _share_cell(rows, "amount_cents", flow_cents, "events", "redeemed_cents"),
        ),
    }


def weekday_cells(issued: list[Record], redemptions: list[Record]) -> dict[str, object]:
    """Issued and redeemed figures per weekday, all seven days stated."""

    def weekday(row: Record, field: str) -> str:
        day = date_of(row.get(field))
        return WEEKDAYS[day.weekday()] if day is not None else "undated"

    def by_day(rows: list[Record], field: str) -> dict[str, list[Record]]:
        dated = [row for row in rows if date_of(row.get(field)) is not None]
        return grouped_by(dated, lambda row: weekday(row, field))

    sold = by_day(issued, "sold_on")
    spent = by_day(redemptions, "redeemed_on")
    return {
        day: {
            "issued_cards": len(sold.get(day, [])),
            "issued_cents": total_of(sold.get(day, []), "initial_cents"),
            "redemption_events": len(spent.get(day, [])),
            "redeemed_cents": total_of(spent.get(day, []), "amount_cents"),
        }
        for day in WEEKDAYS
    }


def expiry_section(
    live: list[Record], by_card: dict[str, list[Record]], start: date, end: date
) -> tuple[dict[str, object], int]:
    """Expiry cohort figures and stranded cents forfeited in period."""
    cohort = [
        card
        for card in live
        if (expires := card_day(card, "expires_on")) is not None and start <= expires <= end
    ]
    expired = [card for card in cohort if card["status"] == "expired"]
    stranded = sum(
        max(
            int_field(card, "initial_cents")
            - spent_through(
                by_card.get(str(card["code"]), []), card_day(card, "expires_on") or end
            ),
            0,
        )
        for card in expired
    )
    active_past = [card for card in cohort if card["status"] == "active"]
    initial = total_of(cohort, "initial_cents")
    redeemed = sum(spent_through(by_card.get(str(card["code"]), []), end) for card in cohort)
    gift_section = {
        "cards": len(cohort),
        "initial_cents": initial,
        "by_status": count_by(cohort, "status"),
        "expired_cards": len(expired),
        "forfeited_cents": stranded,
        "active_past_expiry_codes": sorted_codes(active_past),
        "active_past_expiry_cents": sum(
            max(
                int_field(card, "initial_cents")
                - spent_through(by_card.get(str(card["code"]), []), end),
                0,
            )
            for card in active_past
        ),
        "redeemed_share_bp": ratio_bp_or_none(redeemed, initial),
        "expired_without_expiry_codes": sorted_codes(
            card
            for card in live
            if card["status"] == "expired" and card_day(card, "expires_on") is None
        ),
    }
    return gift_section, stranded


def integrity_section(
    live: list[Record], recorded: list[Record], cards: dict[str, Record]
) -> dict[str, object]:
    by_card = grouped_by(recorded, "card")
    mismatched: list[str] = []
    drift = 0
    over_redeemed: list[str] = []
    for card in live:
        spent = total_of(by_card.get(str(card["code"]), []), "amount_cents")
        derived = int_field(card, "initial_cents") - spent
        if derived < 0:
            over_redeemed.append(str(card["code"]))
        if int_field(card, "balance_cents") != max(derived, 0):
            mismatched.append(str(card["code"]))
            drift += int_field(card, "balance_cents") - max(derived, 0)
    before_sale = [
        spend
        for spend in recorded
        if str(spend["card"]) in cards
        and (card_day(spend, "redeemed_on") or date.max)
        < (card_day(cards[str(spend["card"])], "sold_on") or date.min)
    ]
    after_expiry = [
        spend
        for spend in recorded
        if str(spend["card"]) in cards
        and (card_day(cards[str(spend["card"])], "expires_on") or date.max)
        < (card_day(spend, "redeemed_on") or date.min)
    ]
    return {
        "balance_mismatch_codes": sorted(mismatched),
        "balance_drift_cents": drift,
        "over_redeemed_codes": sorted(over_redeemed),
        "redemptions_before_sale_events": len(before_sale),
        "redemptions_before_sale_cents": total_of(before_sale, "amount_cents"),
        "redemptions_after_expiry_events": len(after_expiry),
        "redemptions_after_expiry_cents": total_of(after_expiry, "amount_cents"),
    }
