"""Storage sections: cohort agreement cells."""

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


def silo_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # silo dates


def stransfer_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # silo_transfer dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def silo_cells(silo_all: list[Record], silo_start: date, silo_end: date) -> dict[str, object]:
    silo_period = list(silo_all)  # no cohort date recorded
    silo_live = [r for r in silo_period if r["status"] in ("active", "cleaning", "maintenance")]
    silo_closed = [r for r in silo_period if r["status"] in ("archived",)]
    silo_groups = grouped_by(silo_period, "contents")
    silo_cells: dict[str, dict[str, object]] = {}
    for silo_name in sorted(silo_groups):
        silo_own = silo_groups[silo_name]
        silo_share = ratio_bp_or_none(len(silo_own), len(silo_period))
        silo_mean = total_of(silo_own, "capacity_ml") // len(silo_own) if silo_own else None
        silo_live_n = sum(
            1 for r in silo_own if r["status"] in ("active", "cleaning", "maintenance")
        )
        silo_p_own_total = total_of(silo_own, "capacity_ml")
        silo_sec_own_total = total_of(silo_own, "current_ml")
        silo_cells[silo_name] = {
            "silo_count": len(silo_own), "silo_share_bp": silo_share,
            "silo_capacity_ml_total": silo_p_own_total,
            "silo_current_ml_total": silo_sec_own_total,
            "silo_by_status": count_by(silo_own, "status"),
            "silo_codes": sorted(str(r["code"]) for r in silo_own),
            "silo_capacity_ml_mean": silo_mean, "silo_live": silo_live_n,
        }  # fmt: skip
    silo_tot0 = total_of(silo_period, "capacity_ml")
    silo_tot1 = total_of(silo_period, "current_ml")
    silo_ranked = sorted(silo_period, key=lambda r: (-int_field(r, "capacity_ml"), str(r["code"])))
    silo_days: list[date] = []
    silo_weekend = 0
    silo_lags = [int_field(r, "current_ml") - int_field(r, "capacity_ml") for r in silo_period]
    silo_matrix = {
        f"{g}|{st}": n
        for g in sorted(silo_groups)
        for st, n in sorted(count_by(silo_groups[g], "status").items())
    }
    silo_p_dist = distribution(int_field(r, "capacity_ml") for r in silo_period)
    silo_sec_dist = distribution(int_field(r, "current_ml") for r in silo_period)
    silo_top = top_of({k: len(v) for k, v in silo_groups.items()}, len(silo_period), "silo_rows")
    silo_zero = sorted(str(r["code"]) for r in silo_period if not int_field(r, "capacity_ml"))
    silo_missing = sorted(str(r["code"]) for r in silo_period if not r.get("location"))
    silo_with_n = sum(1 for r in silo_period if r.get("location"))
    silo_with_bp = ratio_bp_or_none(silo_with_n, len(silo_period))
    silo_per_bp = ratio_bp_or_none(silo_tot1, silo_tot0)
    silo_lag_dist = distribution(silo_lags)
    silo_span = (silo_days[-1] - silo_days[0]).days if len(silo_days) > 1 else None
    silo_live_bp = ratio_bp_or_none(len(silo_live), len(silo_period))
    silo_largest = str(silo_ranked[0]["code"]) if silo_ranked else None
    silo_smallest = str(silo_ranked[-1]["code"]) if silo_ranked else None
    silo_earliest = silo_days[0].isoformat() if silo_days else None
    silo_latest = silo_days[-1].isoformat() if silo_days else None
    return {
        "silo_period_count": len(silo_period), "silo_all_count": len(silo_all),
        "silo_by_status": count_by(silo_period, "status"), "silo_live_count": len(silo_live),
        "silo_closed_count": len(silo_closed), "silo_live_bp": silo_live_bp,
        "silo_capacity_ml_total": silo_tot0, "silo_current_ml_total": silo_tot1,
        "silo_capacity_ml_distribution": silo_p_dist,
        "silo_current_ml_distribution": silo_sec_dist, "silo_lag_distribution": silo_lag_dist,
        "silo_weekend_count": silo_weekend, "silo_distinct_contents": len(silo_groups),
        "silo_top_contents": silo_top, "silo_largest": silo_largest,
        "silo_smallest": silo_smallest, "silo_zero_capacity_ml": silo_zero,
        "silo_missing_location": silo_missing, "silo_with_location_bp": silo_with_bp,
        "silo_earliest": silo_earliest, "silo_latest": silo_latest, "silo_span_days": silo_span,
        "silo_current_ml_per_capacity_ml_bp": silo_per_bp,
        "silo_live_codes": sorted(str(r["code"]) for r in silo_live),
        "silo_closed_codes": sorted(str(r["code"]) for r in silo_closed),
        "silo_status_matrix": silo_matrix, "by_contents": silo_cells,
    }  # fmt: skip


def stransfer_cells(
    stransfer_all: list[Record], stransfer_start: date, stransfer_end: date
) -> dict[str, object]:
    stransfer_period = [
        r
        for r in stransfer_all
        if _in(stransfer_day(r, "transferred_on"), stransfer_start, stransfer_end)
    ]
    stransfer_live = [r for r in stransfer_period if r["status"] in ("planned",)]
    stransfer_closed = [r for r in stransfer_period if r["status"] in ("completed", "cancelled")]
    stransfer_groups = grouped_by(stransfer_period, "from_silo")
    stransfer_cells: dict[str, dict[str, object]] = {}
    for stransfer_name in sorted(stransfer_groups):
        stransfer_own = stransfer_groups[stransfer_name]
        stransfer_share = ratio_bp_or_none(len(stransfer_own), len(stransfer_period))
        stransfer_mean = (
            total_of(stransfer_own, "volume_ml") // len(stransfer_own) if stransfer_own else None
        )
        stransfer_live_n = sum(1 for r in stransfer_own if r["status"] in ("planned",))
        stransfer_p_own_total = total_of(stransfer_own, "volume_ml")
        stransfer_cells[stransfer_name] = {
            "stransfer_count": len(stransfer_own), "stransfer_share_bp": stransfer_share,
            "stransfer_volume_ml_total": stransfer_p_own_total,
            "stransfer_own_count": len(stransfer_own),
            "stransfer_by_status": count_by(stransfer_own, "status"),
            "stransfer_codes": sorted(str(r["code"]) for r in stransfer_own),
            "stransfer_volume_ml_mean": stransfer_mean, "stransfer_live": stransfer_live_n,
        }  # fmt: skip
    stransfer_tot0 = total_of(stransfer_period, "volume_ml")
    stransfer_ranked = sorted(
        stransfer_period, key=lambda r: (-int_field(r, "volume_ml"), str(r["code"]))
    )
    stransfer_days = sorted(
        d for r in stransfer_period if (d := stransfer_day(r, "transferred_on"))
    )
    stransfer_weekend = sum(1 for d in stransfer_days if d.weekday() >= 5)
    stransfer_lags = [
        int_field(r, "volume_ml") - int_field(r, "volume_ml") for r in stransfer_period
    ]
    stransfer_matrix = {
        f"{g}|{st}": n
        for g in sorted(stransfer_groups)
        for st, n in sorted(count_by(stransfer_groups[g], "status").items())
    }
    stransfer_p_dist = distribution(int_field(r, "volume_ml") for r in stransfer_period)
    stransfer_top = top_of(
        {k: len(v) for k, v in stransfer_groups.items()}, len(stransfer_period), "stransfer_rows"
    )
    stransfer_zero = sorted(
        str(r["code"]) for r in stransfer_period if not int_field(r, "volume_ml")
    )
    stransfer_missing = sorted(str(r["code"]) for r in stransfer_period if not r.get("note"))
    stransfer_with_n = sum(1 for r in stransfer_period if r.get("note"))
    stransfer_with_bp = ratio_bp_or_none(stransfer_with_n, len(stransfer_period))
    stransfer_lag_dist = distribution(stransfer_lags)
    stransfer_span = (
        (stransfer_days[-1] - stransfer_days[0]).days if len(stransfer_days) > 1 else None
    )
    stransfer_live_bp = ratio_bp_or_none(len(stransfer_live), len(stransfer_period))
    stransfer_largest = str(stransfer_ranked[0]["code"]) if stransfer_ranked else None
    stransfer_smallest = str(stransfer_ranked[-1]["code"]) if stransfer_ranked else None
    stransfer_earliest = stransfer_days[0].isoformat() if stransfer_days else None
    stransfer_latest = stransfer_days[-1].isoformat() if stransfer_days else None
    return {
        "stransfer_period_count": len(stransfer_period),
        "stransfer_all_count": len(stransfer_all),
        "stransfer_by_status": count_by(stransfer_period, "status"),
        "stransfer_live_count": len(stransfer_live),
        "stransfer_closed_count": len(stransfer_closed), "stransfer_live_bp": stransfer_live_bp,
        "stransfer_volume_ml_total": stransfer_tot0,
        "stransfer_volume_ml_distribution": stransfer_p_dist,
        "stransfer_lag_distribution": stransfer_lag_dist,
        "stransfer_weekend_count": stransfer_weekend,
        "stransfer_distinct_from_silo": len(stransfer_groups),
        "stransfer_top_from_silo": stransfer_top, "stransfer_largest": stransfer_largest,
        "stransfer_smallest": stransfer_smallest, "stransfer_zero_volume_ml": stransfer_zero,
        "stransfer_missing_note": stransfer_missing, "stransfer_with_note_bp": stransfer_with_bp,
        "stransfer_earliest": stransfer_earliest, "stransfer_latest": stransfer_latest,
        "stransfer_span_days": stransfer_span,
        "stransfer_live_codes": sorted(str(r["code"]) for r in stransfer_live),
        "stransfer_closed_codes": sorted(str(r["code"]) for r in stransfer_closed),
        "stransfer_status_matrix": stransfer_matrix, "by_from_silo": stransfer_cells,
    }  # fmt: skip
