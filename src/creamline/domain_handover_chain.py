"""Handover chain integrity: custody continuity per shipment.

The handover report counts a period's handovers, warmth, and
disputes. It does not follow one shipment through its chain: a
shipment may pass dispatch to carrier to depot to customer, and
the chain is only sound when each receiver is the next giver, the
seal stated at one handover is the seal stated at the next, and
temperature does not climb between custodies. This report orders
each shipment's handovers by date then code and judges the links
between consecutive handovers whose later link falls in the
period, so a break is dated where it was discovered.

Party names are free text, compared stripped and case-folded --
the same normalisation the same-party validator uses -- so
``Northgate Logistics`` receiving and ``northgate logistics``
giving is continuity, not a break. A seal stated at one handover
and missing or different at the next is a seal break; two
unstated seals state nothing and are counted apart, never as
continuity. Warmth is the established 8000 mdeg excursion limit.
Delivered shipments with no handover at all stand named with
their units: custody that was never recorded is the exposure.
No handover time, vehicle, or signature is recorded: those
figures are ``None`` with basis.
"""

from __future__ import annotations

from itertools import pairwise

from creamline.declarations import Record
from creamline.domain_distribution import EXCURSION_LIMIT_MDEG
from creamline.domain_handover_sections import (
    chain_cells,
    dispute_section,
    party_cells,
    shipment_cells,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import count_by, distribution, grouped_by, in_period, ratio_bp_or_none
from creamline.units import date_of, int_field, period_bounds, previous_period

_HANDOVER_CHAIN_BASIS = {
    "cohort": "handovers handed over in the period; chain links are "
    "judged where the later handover falls in the period",
    "ordering": "a shipment's handovers ordered by handed_over_on, "
    "then code, over all recorded handovers",
    "party_continuity": "receiver of one handover against giver of "
    "the next, stripped and case-folded; a mismatch is a break",
    "seal_continuity": "seal stated at both links must match exactly; "
    "stated-then-missing or changed is a break, both unstated apart",
    "warming": "temperature change between consecutive handovers in "
    "milli-degrees; positive is warming in custody",
    "warm": "temperature above the 8000 mdeg excursion limit, the same limit confirmation enforces",
    "coverage": "shipments delivered in the period with at least one "
    "handover ever recorded against those with none",
    "previous": "the same link and coverage derivations over the "
    "previous period; deltas are current less previous",
}

_HANDOVER_CHAIN_GAPS = {
    "handed_over_at": None,
    "vehicle": None,
    "signature": None,
    "seal_photograph": None,
    "custody_duration_minutes": None,
}


def _party(name: object) -> str:
    return str(name or "").strip().lower()


def _seal(handover: Record) -> str:
    return str(handover.get("seal_number") or "").strip()


def _ordered(handovers: list[Record]) -> list[Record]:
    return sorted(handovers, key=lambda row: (str(row["handed_over_on"]), str(row["code"])))


def _links(handovers: list[Record], period: str) -> list[tuple[Record, Record]]:
    """Consecutive handover pairs whose later link is in the period."""
    pairs: list[tuple[Record, Record]] = []
    for chain in grouped_by(handovers, "shipment").values():
        ordered = _ordered(chain)
        for earlier, later in pairwise(ordered):
            if str(later["handed_over_on"]).startswith(period):
                pairs.append((earlier, later))
    return pairs


def _link_section(pairs: list[tuple[Record, Record]]) -> dict[str, object]:
    party_breaks = [
        later
        for earlier, later in pairs
        if _party(earlier["to_party"]) != _party(later["from_party"])
    ]
    seal_breaks: list[Record] = []
    seal_unstated = 0
    seal_held = 0
    for earlier, later in pairs:
        first_seal, next_seal = _seal(earlier), _seal(later)
        if first_seal and next_seal and first_seal == next_seal:
            seal_held += 1
        elif not first_seal and not next_seal:
            seal_unstated += 1
        else:
            seal_breaks.append(later)
    warming = [
        int_field(later, "temperature_mdeg") - int_field(earlier, "temperature_mdeg")
        for earlier, later in pairs
    ]
    gaps = [
        (later_day - earlier_day).days
        for earlier, later in pairs
        if (earlier_day := date_of(earlier.get("handed_over_on"))) is not None
        and (later_day := date_of(later.get("handed_over_on"))) is not None
    ]
    return {
        "links": len(pairs),
        "party_break_codes": sorted(str(row["code"]) for row in party_breaks),
        "party_continuity_bp": ratio_bp_or_none(len(pairs) - len(party_breaks), len(pairs)),
        "seal_held": seal_held,
        "seal_break_codes": sorted(str(row["code"]) for row in seal_breaks),
        "seal_unstated_links": seal_unstated,
        "warming_mdeg": distribution(warming),
        "warming_links": sum(1 for change in warming if change > 0),
        "cooling_links": sum(1 for change in warming if change < 0),
        "custody_gap_days": distribution(gaps),
        "same_day_links": sum(1 for gap in gaps if gap == 0),
    }


def _headline(handovers: list[Record], shipments: list[Record], period: str) -> dict[str, object]:
    """Link breaks and delivered coverage for one period."""
    pairs = _links(handovers, period)
    links = _link_section(pairs)
    delivered = [
        row for row in in_period(shipments, "delivered_on", period) if row["status"] == "delivered"
    ]
    handed = {str(row["shipment"]) for row in handovers}
    uncovered = [row for row in delivered if str(row["code"]) not in handed]
    return {
        "handovers": len(in_period(handovers, "handed_over_on", period)),
        "links": links["links"],
        "party_breaks": len(links["party_break_codes"]),  # type: ignore[arg-type]
        "seal_breaks": len(links["seal_break_codes"]),  # type: ignore[arg-type]
        "delivered_shipments": len(delivered),
        "uncovered_shipments": len(uncovered),
        "uncovered_units": sum(int_field(row, "units") for row in uncovered),
    }


def handover_chain_report(store: Store, period: str) -> dict[str, object]:
    """Custody continuity over one period's handover links."""
    _chain_start, chain_end = period_bounds(period)
    handovers = store.all_records("cold_chain_handover")
    shipments = store.all_records("shipment")
    cohort = in_period(handovers, "handed_over_on", period)
    pairs = _links(handovers, period)
    warm = [row for row in cohort if int_field(row, "temperature_mdeg") > EXCURSION_LIMIT_MDEG]
    disputed = [row for row in cohort if row["status"] == "disputed"]
    headline = _headline(handovers, shipments, period)
    previous = _headline(handovers, shipments, previous_period(period))
    shipments_by_code = {str(row["code"]): row for row in shipments}
    chain_sections: dict[str, object] = {
        "cohort": {
            "handovers": len(cohort),
            "shipments": len({str(row["shipment"]) for row in cohort}),
            "by_status": count_by(cohort, "status"),
            "warm_handovers": len(warm),
            "warm_share_bp": ratio_bp_or_none(len(warm), len(cohort)),
            "warmest_mdeg": max(
                (int_field(row, "temperature_mdeg") for row in cohort), default=None
            ),
            "temperature_mdeg": distribution(int_field(row, "temperature_mdeg") for row in cohort),
            "unsealed": sum(1 for row in cohort if not _seal(row)),
            "temperature_bands": {
                "at_or_below_4000": sum(
                    1 for row in cohort if int_field(row, "temperature_mdeg") <= 4000
                ),
                "4001_to_6000": sum(
                    1 for row in cohort if 4000 < int_field(row, "temperature_mdeg") <= 6000
                ),
                "6001_to_8000": sum(
                    1 for row in cohort if 6000 < int_field(row, "temperature_mdeg") <= 8000
                ),
                "above_8000": len(warm),
            },
            "disputed_codes": sorted(str(row["code"]) for row in disputed),
        },
        "links": _link_section(pairs),
        "disputes": dispute_section(handovers, period, chain_end),
        "cells": {
            "party": party_cells(cohort),
            "chain": chain_cells(handovers, cohort),
            "shipment": shipment_cells(shipments, handovers, shipments_by_code, period),
        },
        "previous": {
            "period": previous_period(period),
            **previous,
            "party_breaks_delta": int(str(headline["party_breaks"]))
            - int(str(previous["party_breaks"])),
            "uncovered_units_delta": int(str(headline["uncovered_units"]))
            - int(str(previous["uncovered_units"])),
        },
    }
    return analytics_report(
        period, _HANDOVER_CHAIN_BASIS, chain_sections, gaps=dict(_HANDOVER_CHAIN_GAPS)
    )
