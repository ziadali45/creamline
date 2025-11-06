"""Waste, carbon, and spill analytics for one period.

The environment summary states all-time grams by destination,
carbon intensity period totals per kilogram of cheese, and the
spill register open spills as they stand. This is the period
computation behind them: cost per kilogram by destination, stream,
and contractor, collection cadence, missing transfer notes, carbon
concentration and unrecorded scope/source cells, and drain-spill
notification. Cohorts are dated in the period, status as it stands;
void lines stay counted beside recorded figures. Gaps as ``None``:
waste moisture, contractor distance, emission-factor provenance,
and spill timestamps are unrecorded, so dry-weight diversion,
transport intensity, factor audit, and closure lag are
undeterminable.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.domain_environment import carbon_totals, diversion_bp, waste_grams_by_destination
from creamline.store_api import Store
from creamline.summaries import (
    codes_where,
    count_by,
    distribution,
    grouped_by,
    missing_codes,
    period_report,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sorted_counts,
    sum_by,
)
from creamline.units import date_of, delta_bp, int_field, period_bounds, previous_period

_BASIS = {
    "waste": "recorded collections dated in period; void counted beside, never in grams",
    "cost_per_kg": "cost cents times 1000 over grams, floored; zero grams is None",
    "cadence": "gaps between a stream's in-period collections, days since last at period end",
    "carbon": "recorded lines whose period field is the period; intensity stays carbon-intensity",
    "spills": "spills occurring in period, status as stands; open ageing is at period end",
    "gaps": "moisture, contractor distance, factor provenance, spill timestamps None",
}
_DESTINATIONS = ("recycling", "composting", "animal_feed", "landfill", "hazardous")
_SCOPES = ("scope_1", "scope_2", "scope_3")
_SOURCES = ("gas", "electricity", "diesel", "refrigerant", "milk_supply",
            "packaging", "transport", "other")  # fmt: skip


def _per_kg(cost_cents: int, grams: int) -> int | None:
    return cost_cents * 1000 // grams if grams else None


def _top(totals: dict[str, int], whole: int, unit: str) -> dict[str, object] | None:
    if not totals:
        return None
    name, value = sorted(totals.items(), key=lambda item: (-item[1], item[0]))[0]
    return {"name": name, unit: value, "share_bp": ratio_bp_or_none(value, whole)}


def _waste_cells(
    groups: dict[str, list[Record]], total_grams: int, total_cost: int
) -> dict[str, dict[str, object]]:
    cells: dict[str, dict[str, object]] = {}
    for name in sorted(groups):
        rows = groups[name]
        grams = sum(int_field(row, "weight_grams") for row in rows)
        cost = sum(int_field(row, "cost_cents") for row in rows)
        cells[name] = {
            "collections": len(rows),
            "grams": grams,
            "grams_share_bp": ratio_bp_or_none(grams, total_grams),
            "cost_cents": cost,
            "cost_share_bp": ratio_bp_or_none(cost, total_cost),
            "cents_per_kg": _per_kg(cost, grams),
        }
    return cells


def _stream_cells(
    streams: dict[str, Record], grouped: dict[str, list[Record]], end: date
) -> dict[str, dict[str, object]]:
    cells: dict[str, dict[str, object]] = {}
    for code in sorted(grouped):
        rows = sorted(grouped[code], key=lambda row: str(row["collected_on"]))
        days = [day for row in rows if (day := date_of(row["collected_on"])) is not None]
        gaps = [(later - earlier).days for earlier, later in pairwise(days)]
        stream = streams.get(code, {})
        cells[code] = {
            "destination": stream.get("destination"),
            "contractor": stream.get("contractor") or None,
            "collections": len(rows),
            "grams": sum(int_field(row, "weight_grams") for row in rows),
            "cost_cents": sum(int_field(row, "cost_cents") for row in rows),
            "gap_days": distribution(gaps),
            "days_since_last": (end - days[-1]).days if days else None,
            "missing_transfer_notes": codes_where(rows, lambda row: not row.get("transfer_note")),
        }
    return cells


def _waste_figures(store: Store, period: str, end: date) -> dict[str, object]:
    dated = period_rows(store, "waste_collection", "collected_on", period)
    kept = [row for row in dated if row["status"] == "recorded"]
    streams = records_by_code(store, "waste_stream")
    by_destination = waste_grams_by_destination(kept, streams)
    total_grams = sum(by_destination.values())
    total_cost = sum(int_field(row, "cost_cents") for row in kept)
    grouped = grouped_by(kept, "stream")

    def stream_field(field: str) -> Callable[[Record], str]:
        return lambda row: str(streams.get(str(row["stream"]), {}).get(field) or "unstated")

    contractor_groups = grouped_by(kept, stream_field("contractor"))
    contractor_grams = {
        name: sum(int_field(row, "weight_grams") for row in rows)
        for name, rows in contractor_groups.items()
    }
    note_missing = [row for row in kept if not row.get("transfer_note")]
    days = count_by(kept, "collected_on")
    busiest = sorted(days.items(), key=lambda item: (-item[1], item[0]))[:1]
    previous = period_rows(
        store, "waste_collection", "collected_on", previous_period(period),
        only_statuses=("recorded",),
    )  # fmt: skip
    previous_destination = waste_grams_by_destination(previous, streams)
    previous_grams = sum(previous_destination.values())
    return {
        "collections": len(kept),
        "void": len(dated) - len(kept),
        "weight_grams": distribution(int_field(row, "weight_grams") for row in kept),
        "cost_cents": distribution(int_field(row, "cost_cents") for row in kept),
        "cents_per_kg": _per_kg(total_cost, total_grams),
        "diversion_bp": diversion_bp(by_destination) if total_grams else None,
        "landfill_share_bp": ratio_bp_or_none(by_destination.get("landfill", 0), total_grams),
        "hazardous_share_bp": ratio_bp_or_none(by_destination.get("hazardous", 0), total_grams),
        "destinations_without_collections": [
            name for name in _DESTINATIONS if name not in by_destination
        ],
        "by_destination": _waste_cells(
            grouped_by(kept, stream_field("destination")),
            total_grams,
            total_cost,
        ),
        "by_stream": _stream_cells(streams, grouped, end),
        "streams_without_collections": missing_codes(list(streams.values()), grouped),
        "by_contractor": _waste_cells(contractor_groups, total_grams, total_cost),
        "top_contractor": _top(contractor_grams, total_grams, "grams"),
        "missing_transfer_notes": {
            "collections": sorted(str(row["code"]) for row in note_missing),
            "grams_share_bp": ratio_bp_or_none(
                sum(int_field(row, "weight_grams") for row in note_missing), total_grams
            ),
        },
        "zero_cost_collections": codes_where(kept, lambda row: not int_field(row, "cost_cents")),
        "collection_days": {
            "active_days": len(days),
            "busiest_day": busiest[0][0] if busiest else None,
            "busiest_collections": busiest[0][1] if busiest else 0,
        },
        "previous": {
            "period": previous_period(period),
            "collections": len(previous),
            "grams": previous_grams,
            "grams_delta_bp": delta_bp(total_grams, previous_grams),
            "cost_cents": sum(int_field(row, "cost_cents") for row in previous),
            "diversion_bp": diversion_bp(previous_destination) if previous_grams else None,
        },
        "dry_weight_diversion_bp": None,
        "contractor_distance": None,
    }


def _carbon_cells(totals: dict[str, int], whole: int) -> dict[str, dict[str, object]]:
    return {
        name: {"kg_co2e": kg, "share_bp": ratio_bp_or_none(kg, whole)}
        for name, kg in sorted(totals.items())
    }


def _carbon_figures(store: Store, period: str) -> dict[str, object]:
    dated = [row for row in store.all_records("carbon_record") if str(row["period"]) == period]
    kept = [row for row in dated if row["status"] == "recorded"]
    by_scope, by_source = carbon_totals(kept)
    total = sum(by_scope.values())
    cells = grouped_by(kept, lambda row: f"{row['scope']}/{row['source']}")
    previous = [
        row
        for row in store.all_records("carbon_record")
        if str(row["period"]) == previous_period(period) and row["status"] == "recorded"
    ]
    previous_scope, _previous_source = carbon_totals(previous)
    previous_total = sum(previous_scope.values())
    ranked = sorted((int_field(row, "kg_co2e") for row in kept), reverse=True)
    return {
        "records": len(kept),
        "void": len(dated) - len(kept),
        "total_kg_co2e": total,
        "by_scope": _carbon_cells(by_scope, total),
        "by_source": _carbon_cells(by_source, total),
        "scope_1_and_2_share_bp": ratio_bp_or_none(
            by_scope.get("scope_1", 0) + by_scope.get("scope_2", 0), total
        ),
        "top_source": _top(by_source, total, "kg_co2e"),
        "largest_record_share_bp": ratio_bp_or_none(ranked[0] if ranked else 0, total),
        "zero_kg_records": codes_where(kept, lambda row: not int_field(row, "kg_co2e")),
        "duplicate_cells": {
            name: sorted(str(row["code"]) for row in rows)
            for name, rows in sorted(cells.items())
            if len(rows) > 1
        },
        "scopes_without_records": [name for name in _SCOPES if name not in by_scope],
        "sources_without_records": [name for name in _SOURCES if name not in by_source],
        "previous": {
            "period": previous_period(period),
            "total_kg_co2e": previous_total,
            "total_delta_bp": delta_bp(total, previous_total),
            "by_scope_delta_kg": {
                name: by_scope.get(name, 0) - previous_scope.get(name, 0)
                for name in sorted(set(by_scope) | set(previous_scope))
            },
        },
        "emission_factor_provenance": None,
    }


def _spill_figures(store: Store, period: str, end: date) -> dict[str, object]:
    cohort = period_rows(store, "chemical_spill", "occurred_on", period)
    volume = sum(int_field(row, "volume_ml") for row in cohort)
    cost = sum(int_field(row, "cleanup_cost_cents") for row in cohort)
    by_substance = sum_by(cohort, "substance", "volume_ml")
    by_location = count_by(cohort, "location")
    open_at_end = [
        row
        for row in store.all_records("chemical_spill")
        if row["status"] in ("reported", "contained")
        and (day := date_of(row["occurred_on"])) is not None
        and day <= end
    ]
    ages = [
        (end - day).days for row in open_at_end if (day := date_of(row["occurred_on"])) is not None
    ]
    previous = period_rows(store, "chemical_spill", "occurred_on", previous_period(period))
    previous_volume = sum(int_field(row, "volume_ml") for row in previous)
    return {
        "spills": len(cohort),
        "by_status": sorted_counts(cohort, "status"),
        "volume_ml": distribution(int_field(row, "volume_ml") for row in cohort),
        "cleanup_cost_cents": distribution(int_field(row, "cleanup_cost_cents") for row in cohort),
        "cleanup_cents_per_litre": cost * 1000 // volume if volume else None,
        "reached_drain": codes_where(cohort, lambda row: bool(row.get("reached_drain"))),
        "drain_not_notified": codes_where(
            cohort, lambda row: bool(row.get("reached_drain")) and not row.get("authority_notified")
        ),
        "notified_without_drain": codes_where(
            cohort, lambda row: bool(row.get("authority_notified")) and not row.get("reached_drain")
        ),
        "repeat_locations": {
            name: count for name, count in sorted(by_location.items()) if count > 1
        },
        "volume_by_substance_ml": dict(sorted(by_substance.items())),
        "top_substance_share_bp": ratio_bp_or_none(max(by_substance.values(), default=0), volume),
        "zero_cost_closed": codes_where(
            cohort,
            lambda row: row["status"] == "closed" and not int_field(row, "cleanup_cost_cents"),
        ),
        "open_at_period_end": {
            "spills": sorted(str(row["code"]) for row in open_at_end),
            "age_days": distribution(ages),
            "over_30_days": sorted(
                str(row["code"])
                for row in open_at_end
                if (day := date_of(row["occurred_on"])) is not None and (end - day).days > 30
            ),
        },
        "previous": {
            "period": previous_period(period),
            "spills": len(previous),
            "volume_ml": previous_volume,
            "volume_delta_bp": delta_bp(volume, previous_volume),
        },
        "closure_lag_days": None,
    }


def waste_carbon_report(store: Store, period: str) -> dict[str, object]:
    """Period waste diversion/cost, carbon concentration, spill compliance."""
    _start, end = period_bounds(period)
    return period_report(
        period,
        basis=_BASIS,
        waste=_waste_figures(store, period, end),
        carbon=_carbon_figures(store, period),
        spills=_spill_figures(store, period, end),
    )
