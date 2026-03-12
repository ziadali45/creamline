"""Whey contract fulfilment: covered days, pro-rated minima, coverage.

The whey-value report prices used animal-feed whey under the one
active contract covering the period's first day, and utilisation
states the period cohort by disposition. Neither answers the
contract question when a window starts or ends mid-period, or two
buyers overlap: how much of the month each contract actually
covered, what share of its monthly minimum that coverage pro-rates
to, and which animal-feed volume no active contract covered at all.

Coverage is dated by ``collected_on``: a batch counts toward a
contract when it was used as animal feed and collected inside both
the period and the contract window. The pro-rated minimum floors
``min_monthly_ml`` times covered days over days in the month, so a
half-month window is judged against half its minimum, never the
whole. Volume collected while two active contracts overlap is
counted toward both fulfilments -- the records name no buyer per
batch -- and the double-covered volume is stated apart so the
overlap is visible instead of silently double-counted. Draft and
terminated contracts cover nothing; they stand beside the figures.

Quality samples join on the vat batch both records name, so sample
coverage states how much of the period's whey volume came from
batches a sample judged. No collection date, haulage cost, or
protein price is recorded: those figures are ``None`` with basis.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_whey_sections import (
    contract_cells,
    disposition_cells,
    sample_section,
    weekday_cells,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import count_by, distribution, grouped_by, in_period, ratio_bp_or_none
from creamline.units import date_of, int_field, per_of, period_bounds, previous_period

_WHEY_FULFILMENT_BASIS = {
    "cohort": "whey batches collected in the period, every status; "
    "fulfilment counts only used animal-feed batches",
    "coverage": "an active contract covers the period days inside its "
    "starts_on..ends_on window; draft and terminated cover nothing",
    "pro_rated_minimum": "min_monthly_ml times covered days over days "
    "in the month, floored once per contract",
    "fulfilment": "used animal-feed volume collected on covered days "
    "against the pro-rated minimum; no minimum stated is None",
    "overlap": "volume collected under two or more active contracts "
    "counts toward each and is also stated as double-covered",
    "uncovered": "used animal-feed volume collected on days no active "
    "contract covered, named by batch code",
    "value": "covered volume times price_cents_per_1000l over "
    "1,000,000 ml, floored once per contract",
    "samples": "quality samples sampled in the period joined to whey "
    "batches through the vat batch both records name",
    "previous": "the same covered, uncovered, and collected derivations "
    "over the previous period; deltas are current less previous",
}

_WHEY_FULFILMENT_GAPS = {
    "buyer_collection_on": None,
    "haulage_cost_cents": None,
    "protein_price_cents": None,
    "disposal_cost_cents": None,
    "batch_buyer": None,
}


def _covered_days(contract: Record, start: date, end: date) -> int:
    """Period days inside one contract window, zero when disjoint."""
    opens = date_of(contract.get("starts_on")) or end
    closes = date_of(contract.get("ends_on")) or start
    first = max(opens, start)
    last = min(closes, end)
    return max((last - first).days + 1, 0)


def _covers(contract: Record, day: date) -> bool:
    opens = date_of(contract.get("starts_on"))
    closes = date_of(contract.get("ends_on"))
    return opens is not None and closes is not None and opens <= day <= closes


def _feed_batches(cohort: list[Record]) -> list[Record]:
    """Used animal-feed batches: the only volume contracts judge."""
    return [
        batch
        for batch in cohort
        if batch["status"] == "used" and batch["disposition"] == "animal_feed"
    ]


def _feed_volume(batches: list[Record]) -> int:
    return sum(int_field(batch, "volume_ml") for batch in batches)


def _contract_row(
    contract: Record, feed: list[Record], start: date, end: date
) -> dict[str, object]:
    covered = _covered_days(contract, start, end)
    month_days = (end - start).days + 1
    minimum = int_field(contract, "min_monthly_ml")
    pro_rated = minimum * covered // month_days
    mine = [
        batch
        for batch in feed
        if (day := date_of(batch.get("collected_on"))) is not None and _covers(contract, day)
    ]
    volume = _feed_volume(mine)
    price = int_field(contract, "price_cents_per_1000l")
    return {
        "buyer": str(contract["buyer"]),
        "covered_days": covered,
        "month_days": month_days,
        "cover_share_bp": ratio_bp_or_none(covered, month_days),
        "min_monthly_ml": minimum,
        "pro_rated_minimum_ml": pro_rated,
        "covered_batches": len(mine),
        "covered_volume_ml": volume,
        "fulfilment_bp": ratio_bp_or_none(volume, pro_rated),
        "shortfall_ml": max(pro_rated - volume, 0),
        "surplus_ml": max(volume - pro_rated, 0),
        "price_cents_per_1000l": price,
        "covered_value_cents": volume * price // 1_000_000,
        "mean_batch_ml": per_of(volume, len(mine)),
    }


def _coverage_counts(
    feed: list[Record], active: list[Record]
) -> tuple[list[Record], list[Record], list[Record]]:
    """Feed batches split by how many active contracts covered them."""
    uncovered: list[Record] = []
    single: list[Record] = []
    doubled: list[Record] = []
    for batch in feed:
        day = date_of(batch.get("collected_on"))
        hits = sum(1 for contract in active if day is not None and _covers(contract, day))
        bucket = uncovered if hits == 0 else single if hits == 1 else doubled
        bucket.append(batch)
    return uncovered, single, doubled


def _headline(batches: list[Record], contracts: list[Record], period: str) -> dict[str, object]:
    """Collected, covered, and uncovered feed volume for one period."""
    start, end = period_bounds(period)
    cohort = in_period(batches, "collected_on", period)
    feed = _feed_batches(cohort)
    active = [row for row in contracts if row["status"] == "active"]
    uncovered, single, doubled = _coverage_counts(feed, active)
    return {
        "collected_ml": _feed_volume(cohort),
        "feed_ml": _feed_volume(feed),
        "covered_ml": _feed_volume(single) + _feed_volume(doubled),
        "uncovered_ml": _feed_volume(uncovered),
        "double_covered_ml": _feed_volume(doubled),
        "active_contracts": sum(
            1 for contract in active if _covered_days(contract, start, end) > 0
        ),
    }


def whey_fulfilment_report(store: Store, period: str) -> dict[str, object]:
    """Contract coverage and fulfilment for one period's whey."""
    start, end = period_bounds(period)
    batches = store.all_records("whey_batch")
    contracts = store.all_records("whey_contract")
    samples = store.all_records("whey_quality_sample")
    cohort = in_period(batches, "collected_on", period)
    feed = _feed_batches(cohort)
    active = [row for row in contracts if row["status"] == "active"]
    overlapping = [row for row in active if _covered_days(row, start, end) > 0]
    rows = {
        str(contract["code"]): _contract_row(contract, feed, start, end)
        for contract in sorted(overlapping, key=lambda row: str(row["code"]))
    }
    uncovered, single, doubled = _coverage_counts(feed, active)
    headline = _headline(batches, contracts, period)
    previous = _headline(batches, contracts, previous_period(period))
    by_batch = grouped_by(cohort, "batch")
    whey_sections: dict[str, object] = {
        "cohort": {
            "batches": len(cohort),
            "collected_ml": _feed_volume(cohort),
            "batch_volume_ml": distribution(int_field(batch, "volume_ml") for batch in cohort),
            "by_status": count_by(cohort, "status"),
            "vat_batches": len(by_batch),
            "feed_batches": len(feed),
            "feed_ml": _feed_volume(feed),
            "feed_share_bp": ratio_bp_or_none(_feed_volume(feed), _feed_volume(cohort)),
        },
        "contracts": rows,
        "coverage": {
            "active_overlapping": len(overlapping),
            "draft_beside": sum(1 for row in contracts if row["status"] == "draft"),
            "terminated_beside": sum(1 for row in contracts if row["status"] == "terminated"),
            "single_covered_ml": _feed_volume(single),
            "double_covered_ml": _feed_volume(doubled),
            "double_covered_codes": sorted(str(batch["code"]) for batch in doubled),
            "uncovered_ml": _feed_volume(uncovered),
            "uncovered_codes": sorted(str(batch["code"]) for batch in uncovered),
            "uncovered_share_bp": ratio_bp_or_none(_feed_volume(uncovered), _feed_volume(feed)),
        },
        "cells": {
            "disposition": disposition_cells(cohort),
            "contract": contract_cells(rows),
            "weekday": weekday_cells(cohort),
        },
        "samples": sample_section(samples, cohort, period),
        "previous": {
            "period": previous_period(period),
            **previous,
            "collected_delta_ml": int(str(headline["collected_ml"]))
            - int(str(previous["collected_ml"])),
            "covered_delta_ml": int(str(headline["covered_ml"])) - int(str(previous["covered_ml"])),
            "uncovered_delta_ml": int(str(headline["uncovered_ml"]))
            - int(str(previous["uncovered_ml"])),
        },
    }
    return analytics_report(
        period, _WHEY_FULFILMENT_BASIS, whey_sections, gaps=dict(_WHEY_FULFILMENT_GAPS)
    )
