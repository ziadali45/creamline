"""Dairy agreement: cohort agreement cells."""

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


def ybatch_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # yoghurt_batch dates


def srun_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # separator_run dates


def wcontract_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # whey_contract dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def ybatch_cells(
    ybatch_all: list[Record], ybatch_start: date, ybatch_end: date
) -> dict[str, object]:
    ybatch_period = [
        r for r in ybatch_all if _in(ybatch_day(r, "cultured_on"), ybatch_start, ybatch_end)
    ]
    ybatch_live = [r for r in ybatch_period if r["status"] in ("incubating", "set")]
    ybatch_closed = [r for r in ybatch_period if r["status"] in ("packed", "discarded")]
    ybatch_groups = grouped_by(ybatch_period, "silo")
    ybatch_cells: dict[str, dict[str, object]] = {}
    for ybatch_name in sorted(ybatch_groups):
        ybatch_own = ybatch_groups[ybatch_name]
        ybatch_share = ratio_bp_or_none(len(ybatch_own), len(ybatch_period))
        ybatch_mean = total_of(ybatch_own, "milk_ml") // len(ybatch_own) if ybatch_own else None
        ybatch_live_n = sum(1 for r in ybatch_own if r["status"] in ("incubating", "set"))
        ybatch_p_own_total = total_of(ybatch_own, "milk_ml")
        ybatch_sec_own_total = total_of(ybatch_own, "incubation_minutes")
        ybatch_cells[ybatch_name] = {
            "ybatch_count": len(ybatch_own), "ybatch_share_bp": ybatch_share,
            "ybatch_milk_ml_total": ybatch_p_own_total,
            "ybatch_incubation_minutes_total": ybatch_sec_own_total,
            "ybatch_by_status": count_by(ybatch_own, "status"),
            "ybatch_codes": sorted(str(r["code"]) for r in ybatch_own),
            "ybatch_milk_ml_mean": ybatch_mean, "ybatch_live": ybatch_live_n,
        }  # fmt: skip
    ybatch_milk_ml_total = total_of(ybatch_period, "milk_ml")
    ybatch_incubation_minutes_total = total_of(ybatch_period, "incubation_minutes")
    ybatch_ranked = sorted(ybatch_period, key=lambda r: (-int_field(r, "milk_ml"), str(r["code"])))
    ybatch_days = sorted(d for r in ybatch_period if (d := ybatch_day(r, "cultured_on")))
    ybatch_weekend = sum(1 for d in ybatch_days if d.weekday() >= 5)
    ybatch_lags = [
        int_field(r, "incubation_minutes") - int_field(r, "milk_ml") for r in ybatch_period
    ]
    ybatch_matrix = {
        f"{g}|{st}": n
        for g in sorted(ybatch_groups)
        for st, n in sorted(count_by(ybatch_groups[g], "status").items())
    }
    ybatch_p_dist = distribution(int_field(r, "milk_ml") for r in ybatch_period)
    ybatch_sec_dist = distribution(int_field(r, "incubation_minutes") for r in ybatch_period)
    ybatch_top = top_of(
        {k: len(v) for k, v in ybatch_groups.items()}, len(ybatch_period), "ybatch_rows"
    )
    ybatch_zero = sorted(str(r["code"]) for r in ybatch_period if not int_field(r, "milk_ml"))
    ybatch_missing = sorted(str(r["code"]) for r in ybatch_period if not r.get("final_ph_milli"))
    ybatch_with_n = sum(1 for r in ybatch_period if r.get("final_ph_milli"))
    ybatch_with_bp = ratio_bp_or_none(ybatch_with_n, len(ybatch_period))
    ybatch_per_bp = ratio_bp_or_none(ybatch_incubation_minutes_total, ybatch_milk_ml_total)
    ybatch_lag_dist = distribution(ybatch_lags)
    ybatch_span = (ybatch_days[-1] - ybatch_days[0]).days if len(ybatch_days) > 1 else None
    ybatch_live_bp = ratio_bp_or_none(len(ybatch_live), len(ybatch_period))
    ybatch_largest = str(ybatch_ranked[0]["code"]) if ybatch_ranked else None
    ybatch_smallest = str(ybatch_ranked[-1]["code"]) if ybatch_ranked else None
    ybatch_earliest = ybatch_days[0].isoformat() if ybatch_days else None
    ybatch_latest = ybatch_days[-1].isoformat() if ybatch_days else None
    return {
        "ybatch_period_count": len(ybatch_period), "ybatch_all_count": len(ybatch_all),
        "ybatch_by_status": count_by(ybatch_period, "status"),
        "ybatch_live_count": len(ybatch_live), "ybatch_closed_count": len(ybatch_closed),
        "ybatch_live_bp": ybatch_live_bp, "ybatch_milk_ml_total": ybatch_milk_ml_total,
        "ybatch_incubation_minutes_total": ybatch_incubation_minutes_total,
        "ybatch_milk_ml_distribution": ybatch_p_dist,
        "ybatch_incubation_minutes_distribution": ybatch_sec_dist,
        "ybatch_lag_distribution": ybatch_lag_dist, "ybatch_weekend_count": ybatch_weekend,
        "ybatch_distinct_silo": len(ybatch_groups), "ybatch_top_silo": ybatch_top,
        "ybatch_largest": ybatch_largest, "ybatch_smallest": ybatch_smallest,
        "ybatch_zero_milk_ml": ybatch_zero, "ybatch_missing_final_ph_milli": ybatch_missing,
        "ybatch_with_final_ph_milli_bp": ybatch_with_bp, "ybatch_earliest": ybatch_earliest,
        "ybatch_latest": ybatch_latest, "ybatch_span_days": ybatch_span,
        "ybatch_incubation_minutes_per_milk_ml_bp": ybatch_per_bp,
        "ybatch_live_codes": sorted(str(r["code"]) for r in ybatch_live),
        "ybatch_closed_codes": sorted(str(r["code"]) for r in ybatch_closed),
        "ybatch_status_matrix": ybatch_matrix, "by_silo": ybatch_cells,
    }  # fmt: skip


def srun_cells(srun_all: list[Record], srun_start: date, srun_end: date) -> dict[str, object]:
    srun_period = [r for r in srun_all if _in(srun_day(r, "run_on"), srun_start, srun_end)]
    srun_live = [r for r in srun_period if r["status"] in ("recorded",)]
    srun_closed = [r for r in srun_period if r["status"] in ("void",)]
    srun_groups = grouped_by(srun_period, "silo")
    srun_cells: dict[str, dict[str, object]] = {}
    for srun_name in sorted(srun_groups):
        srun_own = srun_groups[srun_name]
        srun_share = ratio_bp_or_none(len(srun_own), len(srun_period))
        srun_mean = total_of(srun_own, "input_ml") // len(srun_own) if srun_own else None
        srun_live_n = sum(1 for r in srun_own if r["status"] in ("recorded",))
        srun_p_own_total = total_of(srun_own, "input_ml")
        srun_sec_own_total = total_of(srun_own, "cream_ml")
        srun_cells[srun_name] = {
            "srun_count": len(srun_own), "srun_share_bp": srun_share,
            "srun_input_ml_total": srun_p_own_total, "srun_cream_ml_total": srun_sec_own_total,
            "srun_by_status": count_by(srun_own, "status"),
            "srun_codes": sorted(str(r["code"]) for r in srun_own),
            "srun_input_ml_mean": srun_mean, "srun_live": srun_live_n,
        }  # fmt: skip
    srun_input_ml_total = total_of(srun_period, "input_ml")
    srun_cream_ml_total = total_of(srun_period, "cream_ml")
    srun_skim_ml_total = total_of(srun_period, "skim_ml")
    srun_sludge_ml_total = total_of(srun_period, "sludge_ml")
    srun_ranked = sorted(srun_period, key=lambda r: (-int_field(r, "input_ml"), str(r["code"])))
    srun_days = sorted(d for r in srun_period if (d := srun_day(r, "run_on")))
    srun_weekend = sum(1 for d in srun_days if d.weekday() >= 5)
    srun_lags = [int_field(r, "cream_ml") - int_field(r, "input_ml") for r in srun_period]
    srun_matrix = {
        f"{g}|{st}": n
        for g in sorted(srun_groups)
        for st, n in sorted(count_by(srun_groups[g], "status").items())
    }
    srun_p_dist = distribution(int_field(r, "input_ml") for r in srun_period)
    srun_sec_dist = distribution(int_field(r, "cream_ml") for r in srun_period)
    srun_top = top_of({k: len(v) for k, v in srun_groups.items()}, len(srun_period), "srun_rows")
    srun_zero = sorted(str(r["code"]) for r in srun_period if not int_field(r, "input_ml"))
    srun_per_bp = ratio_bp_or_none(srun_cream_ml_total, srun_input_ml_total)
    srun_lag_dist = distribution(srun_lags)
    srun_span = (srun_days[-1] - srun_days[0]).days if len(srun_days) > 1 else None
    srun_live_bp = ratio_bp_or_none(len(srun_live), len(srun_period))
    srun_largest = str(srun_ranked[0]["code"]) if srun_ranked else None
    srun_smallest = str(srun_ranked[-1]["code"]) if srun_ranked else None
    srun_earliest = srun_days[0].isoformat() if srun_days else None
    srun_latest = srun_days[-1].isoformat() if srun_days else None
    return {
        "srun_period_count": len(srun_period), "srun_all_count": len(srun_all),
        "srun_by_status": count_by(srun_period, "status"), "srun_live_count": len(srun_live),
        "srun_closed_count": len(srun_closed), "srun_live_bp": srun_live_bp,
        "srun_input_ml_total": srun_input_ml_total, "srun_cream_ml_total": srun_cream_ml_total,
        "srun_skim_ml_total": srun_skim_ml_total, "srun_sludge_ml_total": srun_sludge_ml_total,
        "srun_input_ml_distribution": srun_p_dist, "srun_cream_ml_distribution": srun_sec_dist,
        "srun_lag_distribution": srun_lag_dist, "srun_weekend_count": srun_weekend,
        "srun_distinct_silo": len(srun_groups), "srun_top_silo": srun_top,
        "srun_largest": srun_largest, "srun_smallest": srun_smallest,
        "srun_zero_input_ml": srun_zero, "srun_earliest": srun_earliest,
        "srun_latest": srun_latest, "srun_span_days": srun_span,
        "srun_cream_ml_per_input_ml_bp": srun_per_bp,
        "srun_live_codes": sorted(str(r["code"]) for r in srun_live),
        "srun_closed_codes": sorted(str(r["code"]) for r in srun_closed),
        "srun_status_matrix": srun_matrix, "by_silo": srun_cells,
    }  # fmt: skip


def wcontract_cells(
    wcontract_all: list[Record], wcontract_start: date, wcontract_end: date
) -> dict[str, object]:
    wcontract_period = [
        r
        for r in wcontract_all
        if _in(wcontract_day(r, "starts_on"), wcontract_start, wcontract_end)
    ]
    wcontract_live = [r for r in wcontract_period if r["status"] in ("draft", "active")]
    wcontract_closed = [r for r in wcontract_period if r["status"] in ("terminated",)]
    wcontract_groups = grouped_by(wcontract_period, "buyer")
    wcontract_cells: dict[str, dict[str, object]] = {}
    for wcontract_name in sorted(wcontract_groups):
        wcontract_own = wcontract_groups[wcontract_name]
        wcontract_share = ratio_bp_or_none(len(wcontract_own), len(wcontract_period))
        wcontract_mean = (
            total_of(wcontract_own, "price_cents_per_1000l") // len(wcontract_own)
            if wcontract_own
            else None
        )
        wcontract_live_n = sum(1 for r in wcontract_own if r["status"] in ("draft", "active"))
        wcontract_p_own_total = total_of(wcontract_own, "price_cents_per_1000l")
        wcontract_sec_own_total = total_of(wcontract_own, "min_monthly_ml")
        wcontract_cells[wcontract_name] = {
            "wcontract_count": len(wcontract_own), "wcontract_share_bp": wcontract_share,
            "wcontract_price_cents_per_1000l_total": wcontract_p_own_total,
            "wcontract_min_monthly_ml_total": wcontract_sec_own_total,
            "wcontract_by_status": count_by(wcontract_own, "status"),
            "wcontract_codes": sorted(str(r["code"]) for r in wcontract_own),
            "wcontract_price_cents_per_1000l_mean": wcontract_mean,
            "wcontract_live": wcontract_live_n,
        }  # fmt: skip
    wcontract_price_cents_per_1000l_total = total_of(wcontract_period, "price_cents_per_1000l")
    wcontract_min_monthly_ml_total = total_of(wcontract_period, "min_monthly_ml")
    wcontract_ranked = sorted(
        wcontract_period, key=lambda r: (-int_field(r, "price_cents_per_1000l"), str(r["code"]))
    )
    wcontract_days = sorted(d for r in wcontract_period if (d := wcontract_day(r, "starts_on")))
    wcontract_weekend = sum(1 for d in wcontract_days if d.weekday() >= 5)
    wcontract_lags = [
        (a - b).days
        for r in wcontract_period
        if (a := wcontract_day(r, "ends_on")) and (b := wcontract_day(r, "starts_on"))
    ]
    wcontract_matrix = {
        f"{g}|{st}": n
        for g in sorted(wcontract_groups)
        for st, n in sorted(count_by(wcontract_groups[g], "status").items())
    }
    wcontract_p_dist = distribution(int_field(r, "price_cents_per_1000l") for r in wcontract_period)
    wcontract_sec_dist = distribution(int_field(r, "min_monthly_ml") for r in wcontract_period)
    wcontract_top = top_of(
        {k: len(v) for k, v in wcontract_groups.items()}, len(wcontract_period), "wcontract_rows"
    )
    wcontract_zero = sorted(
        str(r["code"]) for r in wcontract_period if not int_field(r, "price_cents_per_1000l")
    )
    wcontract_missing = sorted(str(r["code"]) for r in wcontract_period if not r.get("ends_on"))
    wcontract_with_n = sum(1 for r in wcontract_period if r.get("ends_on"))
    wcontract_with_bp = ratio_bp_or_none(wcontract_with_n, len(wcontract_period))
    wcontract_per_bp = ratio_bp_or_none(
        wcontract_min_monthly_ml_total, wcontract_price_cents_per_1000l_total
    )
    wcontract_lag_dist = distribution(wcontract_lags)
    wcontract_span = (
        (wcontract_days[-1] - wcontract_days[0]).days if len(wcontract_days) > 1 else None
    )
    wcontract_live_bp = ratio_bp_or_none(len(wcontract_live), len(wcontract_period))
    wcontract_largest = str(wcontract_ranked[0]["code"]) if wcontract_ranked else None
    wcontract_smallest = str(wcontract_ranked[-1]["code"]) if wcontract_ranked else None
    wcontract_earliest = wcontract_days[0].isoformat() if wcontract_days else None
    wcontract_latest = wcontract_days[-1].isoformat() if wcontract_days else None
    return {
        "wcontract_period_count": len(wcontract_period),
        "wcontract_all_count": len(wcontract_all),
        "wcontract_by_status": count_by(wcontract_period, "status"),
        "wcontract_live_count": len(wcontract_live),
        "wcontract_closed_count": len(wcontract_closed), "wcontract_live_bp": wcontract_live_bp,
        "wcontract_price_cents_per_1000l_total": wcontract_price_cents_per_1000l_total,
        "wcontract_min_monthly_ml_total": wcontract_min_monthly_ml_total,
        "wcontract_price_cents_per_1000l_distribution": wcontract_p_dist,
        "wcontract_min_monthly_ml_distribution": wcontract_sec_dist,
        "wcontract_lag_distribution": wcontract_lag_dist,
        "wcontract_weekend_count": wcontract_weekend,
        "wcontract_distinct_buyer": len(wcontract_groups), "wcontract_top_buyer": wcontract_top,
        "wcontract_largest": wcontract_largest, "wcontract_smallest": wcontract_smallest,
        "wcontract_zero_price_cents_per_1000l": wcontract_zero,
        "wcontract_missing_ends_on": wcontract_missing,
        "wcontract_with_ends_on_bp": wcontract_with_bp, "wcontract_earliest": wcontract_earliest,
        "wcontract_latest": wcontract_latest, "wcontract_span_days": wcontract_span,
        "wcontract_min_monthly_ml_per_price_cents_per_1000l_bp": wcontract_per_bp,
        "wcontract_live_codes": sorted(str(r["code"]) for r in wcontract_live),
        "wcontract_closed_codes": sorted(str(r["code"]) for r in wcontract_closed),
        "wcontract_status_matrix": wcontract_matrix, "by_buyer": wcontract_cells,
    }  # fmt: skip
