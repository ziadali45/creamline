"""Packaging agreement: cohort agreement cells."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    ratio_bp_or_none,
    top_of,
    total_of,
)
from creamline.units import date_of, int_field


def flot_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # finished_lot dates


def pallet_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # pallet dates


def lreprint_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # label_reprint dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def flot_cells(flot_all: list[Record], flot_start: date, flot_end: date) -> dict[str, object]:
    flot_period = [r for r in flot_all if _in(flot_day(r, "packed_on"), flot_start, flot_end)]
    flot_live = [r for r in flot_period if r["status"] in ("available", "reserved")]
    flot_closed = [r for r in flot_period if r["status"] in ("shipped", "expired", "recalled")]
    flot_groups = grouped_by(flot_period, "channel")
    flot_cells: dict[str, dict[str, object]] = {}
    for flot_name in sorted(flot_groups):
        flot_own = flot_groups[flot_name]
        flot_share = ratio_bp_or_none(len(flot_own), len(flot_period))
        flot_mean = total_of(flot_own, "units") // len(flot_own) if flot_own else None
        flot_live_n = sum(1 for r in flot_own if r["status"] in ("available", "reserved"))
        flot_cells[flot_name] = {
            "flot_count": len(flot_own), "flot_share_bp": flot_share,
            "flot_units_total": total_of(flot_own, "units"),
            "flot_unit_weight_grams_total": total_of(flot_own, "unit_weight_grams"),
            "flot_by_status": count_by(flot_own, "status"),
            "flot_codes": sorted(str(r["code"]) for r in flot_own), "flot_units_mean": flot_mean,
            "flot_live": flot_live_n,
        }  # fmt: skip
    flot_units_total = total_of(flot_period, "units")
    flot_unit_weight_grams_total = total_of(flot_period, "unit_weight_grams")
    flot_unit_price_cents_total = total_of(flot_period, "unit_price_cents")
    flot_ranked = sorted(flot_period, key=lambda r: (-int_field(r, "units"), str(r["code"])))
    flot_days = sorted(d for r in flot_period if (d := flot_day(r, "packed_on")))
    flot_weekend = sum(1 for d in flot_days if d.weekday() >= 5)
    flot_lags = [
        (a - b).days
        for r in flot_period
        if (a := flot_day(r, "expires_on")) and (b := flot_day(r, "packed_on"))
    ]
    flot_matrix = {
        f"{g}|{st}": n
        for g in sorted(flot_groups)
        for st, n in sorted(count_by(flot_groups[g], "status").items())
    }
    flot_p_dist = distribution(int_field(r, "units") for r in flot_period)
    flot_sec_dist = distribution(int_field(r, "unit_weight_grams") for r in flot_period)
    flot_top = top_of({k: len(v) for k, v in flot_groups.items()}, len(flot_period), "flot_rows")
    flot_zero = sorted(str(r["code"]) for r in flot_period if not int_field(r, "units"))
    flot_per_bp = ratio_bp_or_none(flot_unit_weight_grams_total, flot_units_total)
    flot_lag_dist = distribution(flot_lags)
    flot_span = (flot_days[-1] - flot_days[0]).days if len(flot_days) > 1 else None
    flot_live_bp = ratio_bp_or_none(len(flot_live), len(flot_period))
    flot_largest = str(flot_ranked[0]["code"]) if flot_ranked else None
    flot_smallest = str(flot_ranked[-1]["code"]) if flot_ranked else None
    flot_earliest = flot_days[0].isoformat() if flot_days else None
    flot_latest = flot_days[-1].isoformat() if flot_days else None
    return {
        "flot_period_count": len(flot_period), "flot_all_count": len(flot_all),
        "flot_by_status": count_by(flot_period, "status"), "flot_live_count": len(flot_live),
        "flot_closed_count": len(flot_closed), "flot_live_bp": flot_live_bp,
        "flot_units_total": flot_units_total,
        "flot_unit_weight_grams_total": flot_unit_weight_grams_total,
        "flot_unit_price_cents_total": flot_unit_price_cents_total,
        "flot_units_distribution": flot_p_dist,
        "flot_unit_weight_grams_distribution": flot_sec_dist,
        "flot_lag_distribution": flot_lag_dist, "flot_weekend_count": flot_weekend,
        "flot_distinct_channel": len(flot_groups), "flot_top_channel": flot_top,
        "flot_largest": flot_largest, "flot_smallest": flot_smallest,
        "flot_zero_units": flot_zero, "flot_earliest": flot_earliest, "flot_latest": flot_latest,
        "flot_span_days": flot_span, "flot_unit_weight_grams_per_units_bp": flot_per_bp,
        "flot_live_codes": sorted(str(r["code"]) for r in flot_live),
        "flot_closed_codes": sorted(str(r["code"]) for r in flot_closed),
        "flot_status_matrix": flot_matrix, "by_channel": flot_cells,
    }  # fmt: skip


def pallet_cells(
    pallet_all: list[Record], pallet_start: date, pallet_end: date
) -> dict[str, object]:
    pallet_period = list(pallet_all)  # no cohort date recorded
    pallet_live = [r for r in pallet_period if r["status"] in ("stored",)]
    pallet_closed = [r for r in pallet_period if r["status"] in ("shipped", "archived")]
    pallet_groups = grouped_by(pallet_period, "location")
    pallet_cells: dict[str, dict[str, object]] = {}
    for pallet_name in sorted(pallet_groups):
        pallet_own = pallet_groups[pallet_name]
        pallet_share = ratio_bp_or_none(len(pallet_own), len(pallet_period))
        pallet_mean = total_of(pallet_own, "units") // len(pallet_own) if pallet_own else None
        pallet_live_n = sum(1 for r in pallet_own if r["status"] in ("stored",))
        pallet_cells[pallet_name] = {
            "pallet_count": len(pallet_own), "pallet_share_bp": pallet_share,
            "pallet_units_total": total_of(pallet_own, "units"),
            "pallet_own_count": len(pallet_own),
            "pallet_by_status": count_by(pallet_own, "status"),
            "pallet_codes": sorted(str(r["code"]) for r in pallet_own),
            "pallet_units_mean": pallet_mean, "pallet_live": pallet_live_n,
        }  # fmt: skip
    pallet_units_total = total_of(pallet_period, "units")
    pallet_ranked = sorted(pallet_period, key=lambda r: (-int_field(r, "units"), str(r["code"])))
    pallet_days: list[date] = []
    pallet_weekend = 0
    pallet_lags = [int_field(r, "units") - int_field(r, "units") for r in pallet_period]
    pallet_matrix = {
        f"{g}|{st}": n
        for g in sorted(pallet_groups)
        for st, n in sorted(count_by(pallet_groups[g], "status").items())
    }
    pallet_p_dist = distribution(int_field(r, "units") for r in pallet_period)
    pallet_top = top_of(
        {k: len(v) for k, v in pallet_groups.items()}, len(pallet_period), "pallet_rows"
    )
    pallet_zero = sorted(str(r["code"]) for r in pallet_period if not int_field(r, "units"))
    pallet_lag_dist = distribution(pallet_lags)
    pallet_span = (pallet_days[-1] - pallet_days[0]).days if len(pallet_days) > 1 else None
    pallet_live_bp = ratio_bp_or_none(len(pallet_live), len(pallet_period))
    pallet_largest = str(pallet_ranked[0]["code"]) if pallet_ranked else None
    pallet_smallest = str(pallet_ranked[-1]["code"]) if pallet_ranked else None
    pallet_earliest = pallet_days[0].isoformat() if pallet_days else None
    pallet_latest = pallet_days[-1].isoformat() if pallet_days else None
    return {
        "pallet_period_count": len(pallet_period), "pallet_all_count": len(pallet_all),
        "pallet_by_status": count_by(pallet_period, "status"),
        "pallet_live_count": len(pallet_live), "pallet_closed_count": len(pallet_closed),
        "pallet_live_bp": pallet_live_bp, "pallet_units_total": pallet_units_total,
        "pallet_units_distribution": pallet_p_dist, "pallet_lag_distribution": pallet_lag_dist,
        "pallet_weekend_count": pallet_weekend, "pallet_distinct_location": len(pallet_groups),
        "pallet_top_location": pallet_top, "pallet_largest": pallet_largest,
        "pallet_smallest": pallet_smallest, "pallet_zero_units": pallet_zero,
        "pallet_earliest": pallet_earliest, "pallet_latest": pallet_latest,
        "pallet_span_days": pallet_span,
        "pallet_live_codes": sorted(str(r["code"]) for r in pallet_live),
        "pallet_closed_codes": sorted(str(r["code"]) for r in pallet_closed),
        "pallet_status_matrix": pallet_matrix, "by_location": pallet_cells,
    }  # fmt: skip


def lreprint_cells(
    lreprint_all: list[Record], lreprint_start: date, lreprint_end: date
) -> dict[str, object]:
    lreprint_period = [
        r
        for r in lreprint_all
        if _in(lreprint_day(r, "reprinted_on"), lreprint_start, lreprint_end)
    ]
    lreprint_live = [r for r in lreprint_period if r["status"] in ("recorded",)]
    lreprint_closed = [r for r in lreprint_period if r["status"] in ("void",)]
    lreprint_groups = grouped_by(lreprint_period, "reason")
    lreprint_cells: dict[str, dict[str, object]] = {}
    for lreprint_name in sorted(lreprint_groups):
        lreprint_own = lreprint_groups[lreprint_name]
        lreprint_share = ratio_bp_or_none(len(lreprint_own), len(lreprint_period))
        lreprint_mean = (
            total_of(lreprint_own, "units") // len(lreprint_own) if lreprint_own else None
        )
        lreprint_live_n = sum(1 for r in lreprint_own if r["status"] in ("recorded",))
        lreprint_cells[lreprint_name] = {
            "lreprint_count": len(lreprint_own), "lreprint_share_bp": lreprint_share,
            "lreprint_units_total": total_of(lreprint_own, "units"),
            "lreprint_own_count": len(lreprint_own),
            "lreprint_by_status": count_by(lreprint_own, "status"),
            "lreprint_codes": sorted(str(r["code"]) for r in lreprint_own),
            "lreprint_units_mean": lreprint_mean, "lreprint_live": lreprint_live_n,
        }  # fmt: skip
    lreprint_units_total = total_of(lreprint_period, "units")
    lreprint_ranked = sorted(
        lreprint_period, key=lambda r: (-int_field(r, "units"), str(r["code"]))
    )
    lreprint_days = sorted(d for r in lreprint_period if (d := lreprint_day(r, "reprinted_on")))
    lreprint_weekend = sum(1 for d in lreprint_days if d.weekday() >= 5)
    lreprint_lags = [int_field(r, "units") - int_field(r, "units") for r in lreprint_period]
    lreprint_matrix = {
        f"{g}|{st}": n
        for g in sorted(lreprint_groups)
        for st, n in sorted(count_by(lreprint_groups[g], "status").items())
    }
    lreprint_p_dist = distribution(int_field(r, "units") for r in lreprint_period)
    lreprint_top = top_of(
        {k: len(v) for k, v in lreprint_groups.items()}, len(lreprint_period), "lreprint_rows"
    )
    lreprint_zero = sorted(str(r["code"]) for r in lreprint_period if not int_field(r, "units"))
    lreprint_missing = sorted(str(r["code"]) for r in lreprint_period if not r.get("note"))
    lreprint_with_n = sum(1 for r in lreprint_period if r.get("note"))
    lreprint_with_bp = ratio_bp_or_none(lreprint_with_n, len(lreprint_period))
    lreprint_lag_dist = distribution(lreprint_lags)
    lreprint_span = (lreprint_days[-1] - lreprint_days[0]).days if len(lreprint_days) > 1 else None
    lreprint_live_bp = ratio_bp_or_none(len(lreprint_live), len(lreprint_period))
    lreprint_largest = str(lreprint_ranked[0]["code"]) if lreprint_ranked else None
    lreprint_smallest = str(lreprint_ranked[-1]["code"]) if lreprint_ranked else None
    lreprint_earliest = lreprint_days[0].isoformat() if lreprint_days else None
    lreprint_latest = lreprint_days[-1].isoformat() if lreprint_days else None
    return {
        "lreprint_period_count": len(lreprint_period), "lreprint_all_count": len(lreprint_all),
        "lreprint_by_status": count_by(lreprint_period, "status"),
        "lreprint_live_count": len(lreprint_live), "lreprint_closed_count": len(lreprint_closed),
        "lreprint_live_bp": lreprint_live_bp, "lreprint_units_total": lreprint_units_total,
        "lreprint_units_distribution": lreprint_p_dist,
        "lreprint_lag_distribution": lreprint_lag_dist,
        "lreprint_weekend_count": lreprint_weekend,
        "lreprint_distinct_reason": len(lreprint_groups), "lreprint_top_reason": lreprint_top,
        "lreprint_largest": lreprint_largest, "lreprint_smallest": lreprint_smallest,
        "lreprint_zero_units": lreprint_zero, "lreprint_missing_note": lreprint_missing,
        "lreprint_with_note_bp": lreprint_with_bp, "lreprint_earliest": lreprint_earliest,
        "lreprint_latest": lreprint_latest, "lreprint_span_days": lreprint_span,
        "lreprint_live_codes": sorted(str(r["code"]) for r in lreprint_live),
        "lreprint_closed_codes": sorted(str(r["code"]) for r in lreprint_closed),
        "lreprint_status_matrix": lreprint_matrix, "by_reason": lreprint_cells,
    }  # fmt: skip
