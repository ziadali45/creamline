"""Intake sections: cohort agreement cells."""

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


def mintake_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # milk_intake dates


def itest_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # intake_test dates


def rnotice_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # rejection_notice dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def mintake_cells(
    mintake_all: list[Record], mintake_start: date, mintake_end: date
) -> dict[str, object]:
    mintake_period = [
        r for r in mintake_all if _in(mintake_day(r, "received_on"), mintake_start, mintake_end)
    ]
    mintake_live = [r for r in mintake_period if r["status"] in ("received", "accepted")]
    mintake_closed = [
        r for r in mintake_period if r["status"] in ("rejected", "processed", "archived")
    ]
    mintake_groups = grouped_by(mintake_period, "supplier")
    mintake_cells: dict[str, dict[str, object]] = {}
    for mintake_name in sorted(mintake_groups):
        mintake_own = mintake_groups[mintake_name]
        mintake_share = ratio_bp_or_none(len(mintake_own), len(mintake_period))
        mintake_mean = (
            total_of(mintake_own, "volume_ml") // len(mintake_own) if mintake_own else None
        )
        mintake_live_n = sum(1 for r in mintake_own if r["status"] in ("received", "accepted"))
        mintake_p_own_total = total_of(mintake_own, "volume_ml")
        mintake_sec_own_total = total_of(mintake_own, "temperature_mdeg")
        mintake_cells[mintake_name] = {
            "mintake_count": len(mintake_own), "mintake_share_bp": mintake_share,
            "mintake_volume_ml_total": mintake_p_own_total,
            "mintake_temperature_mdeg_total": mintake_sec_own_total,
            "mintake_by_status": count_by(mintake_own, "status"),
            "mintake_codes": sorted(str(r["code"]) for r in mintake_own),
            "mintake_volume_ml_mean": mintake_mean, "mintake_live": mintake_live_n,
        }  # fmt: skip
    mintake_tot0 = total_of(mintake_period, "volume_ml")
    mintake_tot1 = total_of(mintake_period, "temperature_mdeg")
    mintake_tot2 = total_of(mintake_period, "fat_bp")
    mintake_tot3 = total_of(mintake_period, "protein_bp")
    mintake_ranked = sorted(
        mintake_period, key=lambda r: (-int_field(r, "volume_ml"), str(r["code"]))
    )
    mintake_days = sorted(d for r in mintake_period if (d := mintake_day(r, "received_on")))
    mintake_weekend = sum(1 for d in mintake_days if d.weekday() >= 5)
    mintake_lags = [
        int_field(r, "temperature_mdeg") - int_field(r, "volume_ml") for r in mintake_period
    ]
    mintake_matrix = {
        f"{g}|{st}": n
        for g in sorted(mintake_groups)
        for st, n in sorted(count_by(mintake_groups[g], "status").items())
    }
    mintake_p_dist = distribution(int_field(r, "volume_ml") for r in mintake_period)
    mintake_sec_dist = distribution(int_field(r, "temperature_mdeg") for r in mintake_period)
    mintake_top = top_of(
        {k: len(v) for k, v in mintake_groups.items()}, len(mintake_period), "mintake_rows"
    )
    mintake_zero = sorted(str(r["code"]) for r in mintake_period if not int_field(r, "volume_ml"))
    mintake_missing = sorted(str(r["code"]) for r in mintake_period if not r.get("tanker"))
    mintake_with_n = sum(1 for r in mintake_period if r.get("tanker"))
    mintake_with_bp = ratio_bp_or_none(mintake_with_n, len(mintake_period))
    mintake_per_bp = ratio_bp_or_none(mintake_tot1, mintake_tot0)
    mintake_lag_dist = distribution(mintake_lags)
    mintake_span = (mintake_days[-1] - mintake_days[0]).days if len(mintake_days) > 1 else None
    mintake_live_bp = ratio_bp_or_none(len(mintake_live), len(mintake_period))
    mintake_largest = str(mintake_ranked[0]["code"]) if mintake_ranked else None
    mintake_smallest = str(mintake_ranked[-1]["code"]) if mintake_ranked else None
    mintake_earliest = mintake_days[0].isoformat() if mintake_days else None
    mintake_latest = mintake_days[-1].isoformat() if mintake_days else None
    return {
        "mintake_period_count": len(mintake_period), "mintake_all_count": len(mintake_all),
        "mintake_by_status": count_by(mintake_period, "status"),
        "mintake_live_count": len(mintake_live), "mintake_closed_count": len(mintake_closed),
        "mintake_live_bp": mintake_live_bp, "mintake_volume_ml_total": mintake_tot0,
        "mintake_temperature_mdeg_total": mintake_tot1, "mintake_fat_bp_total": mintake_tot2,
        "mintake_protein_bp_total": mintake_tot3,
        "mintake_volume_ml_distribution": mintake_p_dist,
        "mintake_temperature_mdeg_distribution": mintake_sec_dist,
        "mintake_lag_distribution": mintake_lag_dist, "mintake_weekend_count": mintake_weekend,
        "mintake_distinct_supplier": len(mintake_groups), "mintake_top_supplier": mintake_top,
        "mintake_largest": mintake_largest, "mintake_smallest": mintake_smallest,
        "mintake_zero_volume_ml": mintake_zero, "mintake_missing_tanker": mintake_missing,
        "mintake_with_tanker_bp": mintake_with_bp, "mintake_earliest": mintake_earliest,
        "mintake_latest": mintake_latest, "mintake_span_days": mintake_span,
        "mintake_temperature_mdeg_per_volume_ml_bp": mintake_per_bp,
        "mintake_live_codes": sorted(str(r["code"]) for r in mintake_live),
        "mintake_closed_codes": sorted(str(r["code"]) for r in mintake_closed),
        "mintake_status_matrix": mintake_matrix, "by_supplier": mintake_cells,
    }  # fmt: skip


def itest_cells(itest_all: list[Record], itest_start: date, itest_end: date) -> dict[str, object]:
    itest_period = [r for r in itest_all if _in(itest_day(r, "tested_on"), itest_start, itest_end)]
    itest_live = [r for r in itest_period if r["status"] in ("recorded",)]
    itest_closed = [r for r in itest_period if r["status"] in ("verified", "void")]
    itest_groups = grouped_by(itest_period, "test_type")
    itest_cells: dict[str, dict[str, object]] = {}
    for itest_name in sorted(itest_groups):
        itest_own = itest_groups[itest_name]
        itest_share = ratio_bp_or_none(len(itest_own), len(itest_period))
        itest_mean = total_of(itest_own, "result_value") // len(itest_own) if itest_own else None
        itest_live_n = sum(1 for r in itest_own if r["status"] in ("recorded",))
        itest_p_own_total = total_of(itest_own, "result_value")
        itest_cells[itest_name] = {
            "itest_count": len(itest_own), "itest_share_bp": itest_share,
            "itest_result_value_total": itest_p_own_total, "itest_own_count": len(itest_own),
            "itest_by_status": count_by(itest_own, "status"),
            "itest_codes": sorted(str(r["code"]) for r in itest_own),
            "itest_result_value_mean": itest_mean, "itest_live": itest_live_n,
        }  # fmt: skip
    itest_tot0 = total_of(itest_period, "result_value")
    itest_ranked = sorted(
        itest_period, key=lambda r: (-int_field(r, "result_value"), str(r["code"]))
    )
    itest_days = sorted(d for r in itest_period if (d := itest_day(r, "tested_on")))
    itest_weekend = sum(1 for d in itest_days if d.weekday() >= 5)
    itest_lags = [int_field(r, "result_value") - int_field(r, "result_value") for r in itest_period]
    itest_matrix = {
        f"{g}|{st}": n
        for g in sorted(itest_groups)
        for st, n in sorted(count_by(itest_groups[g], "status").items())
    }
    itest_p_dist = distribution(int_field(r, "result_value") for r in itest_period)
    itest_top = top_of(
        {k: len(v) for k, v in itest_groups.items()}, len(itest_period), "itest_rows"
    )
    itest_zero = sorted(str(r["code"]) for r in itest_period if not int_field(r, "result_value"))
    itest_missing = sorted(str(r["code"]) for r in itest_period if not r.get("unit"))
    itest_with_n = sum(1 for r in itest_period if r.get("unit"))
    itest_with_bp = ratio_bp_or_none(itest_with_n, len(itest_period))
    itest_lag_dist = distribution(itest_lags)
    itest_span = (itest_days[-1] - itest_days[0]).days if len(itest_days) > 1 else None
    itest_live_bp = ratio_bp_or_none(len(itest_live), len(itest_period))
    itest_largest = str(itest_ranked[0]["code"]) if itest_ranked else None
    itest_smallest = str(itest_ranked[-1]["code"]) if itest_ranked else None
    itest_earliest = itest_days[0].isoformat() if itest_days else None
    itest_latest = itest_days[-1].isoformat() if itest_days else None
    return {
        "itest_period_count": len(itest_period), "itest_all_count": len(itest_all),
        "itest_by_status": count_by(itest_period, "status"), "itest_live_count": len(itest_live),
        "itest_closed_count": len(itest_closed), "itest_live_bp": itest_live_bp,
        "itest_result_value_total": itest_tot0, "itest_result_value_distribution": itest_p_dist,
        "itest_lag_distribution": itest_lag_dist, "itest_weekend_count": itest_weekend,
        "itest_distinct_test_type": len(itest_groups), "itest_top_test_type": itest_top,
        "itest_largest": itest_largest, "itest_smallest": itest_smallest,
        "itest_zero_result_value": itest_zero, "itest_missing_unit": itest_missing,
        "itest_with_unit_bp": itest_with_bp, "itest_earliest": itest_earliest,
        "itest_latest": itest_latest, "itest_span_days": itest_span,
        "itest_live_codes": sorted(str(r["code"]) for r in itest_live),
        "itest_closed_codes": sorted(str(r["code"]) for r in itest_closed),
        "itest_status_matrix": itest_matrix, "by_test_type": itest_cells,
    }  # fmt: skip


def rnotice_cells(
    rnotice_all: list[Record], rnotice_start: date, rnotice_end: date
) -> dict[str, object]:
    rnotice_period = [
        r for r in rnotice_all if _in(rnotice_day(r, "notified_on"), rnotice_start, rnotice_end)
    ]
    rnotice_live = [r for r in rnotice_period if r["status"] in ("issued", "acknowledged")]
    rnotice_closed = [r for r in rnotice_period if r["status"] in ("closed",)]
    rnotice_groups = grouped_by(rnotice_period, "disposition")
    rnotice_cells: dict[str, dict[str, object]] = {}
    for rnotice_name in sorted(rnotice_groups):
        rnotice_own = rnotice_groups[rnotice_name]
        rnotice_share = ratio_bp_or_none(len(rnotice_own), len(rnotice_period))
        rnotice_mean = total_of(rnotice_own, "version") // len(rnotice_own) if rnotice_own else None
        rnotice_live_n = sum(1 for r in rnotice_own if r["status"] in ("issued", "acknowledged"))
        rnotice_p_own_total = total_of(rnotice_own, "version")
        rnotice_cells[rnotice_name] = {
            "rnotice_count": len(rnotice_own), "rnotice_share_bp": rnotice_share,
            "rnotice_version_total": rnotice_p_own_total, "rnotice_own_count": len(rnotice_own),
            "rnotice_by_status": count_by(rnotice_own, "status"),
            "rnotice_codes": sorted(str(r["code"]) for r in rnotice_own),
            "rnotice_version_mean": rnotice_mean, "rnotice_live": rnotice_live_n,
        }  # fmt: skip
    rnotice_tot0 = total_of(rnotice_period, "version")
    rnotice_ranked = sorted(
        rnotice_period, key=lambda r: (-int_field(r, "version"), str(r["code"]))
    )
    rnotice_days = sorted(d for r in rnotice_period if (d := rnotice_day(r, "notified_on")))
    rnotice_weekend = sum(1 for d in rnotice_days if d.weekday() >= 5)
    rnotice_lags = [int_field(r, "version") - int_field(r, "version") for r in rnotice_period]
    rnotice_matrix = {
        f"{g}|{st}": n
        for g in sorted(rnotice_groups)
        for st, n in sorted(count_by(rnotice_groups[g], "status").items())
    }
    rnotice_p_dist = distribution(int_field(r, "version") for r in rnotice_period)
    rnotice_top = top_of(
        {k: len(v) for k, v in rnotice_groups.items()}, len(rnotice_period), "rnotice_rows"
    )
    rnotice_zero = sorted(str(r["code"]) for r in rnotice_period if not int_field(r, "version"))
    rnotice_lag_dist = distribution(rnotice_lags)
    rnotice_span = (rnotice_days[-1] - rnotice_days[0]).days if len(rnotice_days) > 1 else None
    rnotice_live_bp = ratio_bp_or_none(len(rnotice_live), len(rnotice_period))
    rnotice_largest = str(rnotice_ranked[0]["code"]) if rnotice_ranked else None
    rnotice_smallest = str(rnotice_ranked[-1]["code"]) if rnotice_ranked else None
    rnotice_earliest = rnotice_days[0].isoformat() if rnotice_days else None
    rnotice_latest = rnotice_days[-1].isoformat() if rnotice_days else None
    return {
        "rnotice_period_count": len(rnotice_period), "rnotice_all_count": len(rnotice_all),
        "rnotice_by_status": count_by(rnotice_period, "status"),
        "rnotice_live_count": len(rnotice_live), "rnotice_closed_count": len(rnotice_closed),
        "rnotice_live_bp": rnotice_live_bp, "rnotice_version_total": rnotice_tot0,
        "rnotice_version_distribution": rnotice_p_dist,
        "rnotice_lag_distribution": rnotice_lag_dist, "rnotice_weekend_count": rnotice_weekend,
        "rnotice_distinct_disposition": len(rnotice_groups),
        "rnotice_top_disposition": rnotice_top, "rnotice_largest": rnotice_largest,
        "rnotice_smallest": rnotice_smallest, "rnotice_zero_version": rnotice_zero,
        "rnotice_earliest": rnotice_earliest, "rnotice_latest": rnotice_latest,
        "rnotice_span_days": rnotice_span,
        "rnotice_live_codes": sorted(str(r["code"]) for r in rnotice_live),
        "rnotice_closed_codes": sorted(str(r["code"]) for r in rnotice_closed),
        "rnotice_status_matrix": rnotice_matrix, "by_disposition": rnotice_cells,
    }  # fmt: skip
