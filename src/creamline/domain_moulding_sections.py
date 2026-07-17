"""Moulding sections: cohort agreement cells."""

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


def mrun_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # moulding_run dates


def pcycle_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # press_cycle dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def mrun_cells(mrun_all: list[Record], mrun_start: date, mrun_end: date) -> dict[str, object]:
    mrun_period = [r for r in mrun_all if _in(mrun_day(r, "moulded_on"), mrun_start, mrun_end)]
    mrun_live = [r for r in mrun_period if r["status"] in ("moulding", "pressing")]
    mrun_closed = [r for r in mrun_period if r["status"] in ("completed", "abandoned")]
    mrun_groups = grouped_by(mrun_period, "batch")
    mrun_cells: dict[str, dict[str, object]] = {}
    for mrun_name in sorted(mrun_groups):
        mrun_own = mrun_groups[mrun_name]
        mrun_share = ratio_bp_or_none(len(mrun_own), len(mrun_period))
        mrun_mean = total_of(mrun_own, "mould_count") // len(mrun_own) if mrun_own else None
        mrun_live_n = sum(1 for r in mrun_own if r["status"] in ("moulding", "pressing"))
        mrun_cells[mrun_name] = {
            "mrun_count": len(mrun_own), "mrun_share_bp": mrun_share,
            "mrun_mould_count_total": total_of(mrun_own, "mould_count"),
            "mrun_wheel_weight_grams_total": total_of(mrun_own, "wheel_weight_grams"),
            "mrun_by_status": count_by(mrun_own, "status"),
            "mrun_codes": sorted(str(r["code"]) for r in mrun_own),
            "mrun_mould_count_mean": mrun_mean, "mrun_live": mrun_live_n,
        }  # fmt: skip
    mrun_mould_count_total = total_of(mrun_period, "mould_count")
    mrun_wheel_weight_grams_total = total_of(mrun_period, "wheel_weight_grams")
    mrun_total_grams_total = total_of(mrun_period, "total_grams")
    mrun_ranked = sorted(mrun_period, key=lambda r: (-int_field(r, "mould_count"), str(r["code"])))
    mrun_days = sorted(d for r in mrun_period if (d := mrun_day(r, "moulded_on")))
    mrun_weekend = sum(1 for d in mrun_days if d.weekday() >= 5)
    mrun_lags = [
        int_field(r, "wheel_weight_grams") - int_field(r, "mould_count") for r in mrun_period
    ]
    mrun_matrix = {
        f"{g}|{st}": n
        for g in sorted(mrun_groups)
        for st, n in sorted(count_by(mrun_groups[g], "status").items())
    }
    mrun_p_dist = distribution(int_field(r, "mould_count") for r in mrun_period)
    mrun_sec_dist = distribution(int_field(r, "wheel_weight_grams") for r in mrun_period)
    mrun_top = top_of({k: len(v) for k, v in mrun_groups.items()}, len(mrun_period), "mrun_rows")
    mrun_zero = sorted(str(r["code"]) for r in mrun_period if not int_field(r, "mould_count"))
    mrun_missing = sorted(str(r["code"]) for r in mrun_period if not r.get("mould_type"))
    mrun_with_n = sum(1 for r in mrun_period if r.get("mould_type"))
    mrun_with_bp = ratio_bp_or_none(mrun_with_n, len(mrun_period))
    mrun_per_bp = ratio_bp_or_none(mrun_wheel_weight_grams_total, mrun_mould_count_total)
    mrun_lag_dist = distribution(mrun_lags)
    mrun_span = (mrun_days[-1] - mrun_days[0]).days if len(mrun_days) > 1 else None
    return {
        "mrun_period_count": len(mrun_period), "mrun_all_count": len(mrun_all),
        "mrun_by_status": count_by(mrun_period, "status"), "mrun_live_count": len(mrun_live),
        "mrun_closed_count": len(mrun_closed),
        "mrun_live_bp": ratio_bp_or_none(len(mrun_live), len(mrun_period)),
        "mrun_mould_count_total": mrun_mould_count_total,
        "mrun_wheel_weight_grams_total": mrun_wheel_weight_grams_total,
        "mrun_total_grams_total": mrun_total_grams_total,
        "mrun_mould_count_distribution": mrun_p_dist,
        "mrun_wheel_weight_grams_distribution": mrun_sec_dist,
        "mrun_lag_distribution": mrun_lag_dist, "mrun_weekend_count": mrun_weekend,
        "mrun_distinct_batch": len(mrun_groups), "mrun_top_batch": mrun_top,
        "mrun_largest": str(mrun_ranked[0]["code"]) if mrun_ranked else None,
        "mrun_smallest": str(mrun_ranked[-1]["code"]) if mrun_ranked else None,
        "mrun_zero_mould_count": mrun_zero, "mrun_missing_mould_type": mrun_missing,
        "mrun_with_mould_type_bp": mrun_with_bp,
        "mrun_earliest": mrun_days[0].isoformat() if mrun_days else None,
        "mrun_latest": mrun_days[-1].isoformat() if mrun_days else None,
        "mrun_span_days": mrun_span, "mrun_wheel_weight_grams_per_mould_count_bp": mrun_per_bp,
        "mrun_live_codes": sorted(str(r["code"]) for r in mrun_live),
        "mrun_closed_codes": sorted(str(r["code"]) for r in mrun_closed),
        "mrun_status_matrix": mrun_matrix, "by_batch": mrun_cells,
    }  # fmt: skip


def pcycle_cells(
    pcycle_all: list[Record], pcycle_start: date, pcycle_end: date
) -> dict[str, object]:
    pcycle_period = list(pcycle_all)  # no cohort date recorded
    pcycle_live = [r for r in pcycle_period if r["status"] in ("pending",)]
    pcycle_closed = [r for r in pcycle_period if r["status"] in ("done", "skipped")]
    pcycle_groups = grouped_by(pcycle_period, "run")
    pcycle_cells: dict[str, dict[str, object]] = {}
    for pcycle_name in sorted(pcycle_groups):
        pcycle_own = pcycle_groups[pcycle_name]
        pcycle_share = ratio_bp_or_none(len(pcycle_own), len(pcycle_period))
        pcycle_mean = total_of(pcycle_own, "sequence") // len(pcycle_own) if pcycle_own else None
        pcycle_live_n = sum(1 for r in pcycle_own if r["status"] in ("pending",))
        pcycle_cells[pcycle_name] = {
            "pcycle_count": len(pcycle_own), "pcycle_share_bp": pcycle_share,
            "pcycle_sequence_total": total_of(pcycle_own, "sequence"),
            "pcycle_pressure_kpa_total": total_of(pcycle_own, "pressure_kpa"),
            "pcycle_by_status": count_by(pcycle_own, "status"),
            "pcycle_codes": sorted(str(r["code"]) for r in pcycle_own),
            "pcycle_sequence_mean": pcycle_mean, "pcycle_live": pcycle_live_n,
        }  # fmt: skip
    pcycle_sequence_total = total_of(pcycle_period, "sequence")
    pcycle_pressure_kpa_total = total_of(pcycle_period, "pressure_kpa")
    pcycle_minutes_total = total_of(pcycle_period, "minutes")
    pcycle_actual_minutes_total = total_of(pcycle_period, "actual_minutes")
    pcycle_ranked = sorted(pcycle_period, key=lambda r: (-int_field(r, "sequence"), str(r["code"])))
    pcycle_days: list[date] = []
    pcycle_weekend = 0
    pcycle_lags = [int_field(r, "pressure_kpa") - int_field(r, "sequence") for r in pcycle_period]
    pcycle_matrix = {
        f"{g}|{st}": n
        for g in sorted(pcycle_groups)
        for st, n in sorted(count_by(pcycle_groups[g], "status").items())
    }
    pcycle_p_dist = distribution(int_field(r, "sequence") for r in pcycle_period)
    pcycle_sec_dist = distribution(int_field(r, "pressure_kpa") for r in pcycle_period)
    pcycle_top = top_of(
        {k: len(v) for k, v in pcycle_groups.items()}, len(pcycle_period), "pcycle_rows"
    )
    pcycle_zero = sorted(str(r["code"]) for r in pcycle_period if not int_field(r, "sequence"))
    pcycle_per_bp = ratio_bp_or_none(pcycle_pressure_kpa_total, pcycle_sequence_total)
    pcycle_lag_dist = distribution(pcycle_lags)
    pcycle_span = (pcycle_days[-1] - pcycle_days[0]).days if len(pcycle_days) > 1 else None
    return {
        "pcycle_period_count": len(pcycle_period), "pcycle_all_count": len(pcycle_all),
        "pcycle_by_status": count_by(pcycle_period, "status"),
        "pcycle_live_count": len(pcycle_live), "pcycle_closed_count": len(pcycle_closed),
        "pcycle_live_bp": ratio_bp_or_none(len(pcycle_live), len(pcycle_period)),
        "pcycle_sequence_total": pcycle_sequence_total,
        "pcycle_pressure_kpa_total": pcycle_pressure_kpa_total,
        "pcycle_minutes_total": pcycle_minutes_total,
        "pcycle_actual_minutes_total": pcycle_actual_minutes_total,
        "pcycle_sequence_distribution": pcycle_p_dist,
        "pcycle_pressure_kpa_distribution": pcycle_sec_dist,
        "pcycle_lag_distribution": pcycle_lag_dist, "pcycle_weekend_count": pcycle_weekend,
        "pcycle_distinct_run": len(pcycle_groups), "pcycle_top_run": pcycle_top,
        "pcycle_largest": str(pcycle_ranked[0]["code"]) if pcycle_ranked else None,
        "pcycle_smallest": str(pcycle_ranked[-1]["code"]) if pcycle_ranked else None,
        "pcycle_zero_sequence": pcycle_zero,
        "pcycle_earliest": pcycle_days[0].isoformat() if pcycle_days else None,
        "pcycle_latest": pcycle_days[-1].isoformat() if pcycle_days else None,
        "pcycle_span_days": pcycle_span, "pcycle_pressure_kpa_per_sequence_bp": pcycle_per_bp,
        "pcycle_live_codes": sorted(str(r["code"]) for r in pcycle_live),
        "pcycle_closed_codes": sorted(str(r["code"]) for r in pcycle_closed),
        "pcycle_status_matrix": pcycle_matrix, "by_run": pcycle_cells,
    }  # fmt: skip
