"""Storage agreement: cohort agreement cells."""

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


def past_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # pasteurisation_run dates


def sculture_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # starter_culture dates


def rlot_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # rennet_lot dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def past_cells(past_all: list[Record], past_start: date, past_end: date) -> dict[str, object]:
    past_period = [r for r in past_all if _in(past_day(r, "run_on"), past_start, past_end)]
    past_live = [r for r in past_period if r["status"] in ("planned", "running")]
    past_closed = [r for r in past_period if r["status"] in ("completed", "failed", "diverted")]
    past_groups = grouped_by(past_period, "method")
    past_cells: dict[str, dict[str, object]] = {}
    for past_name in sorted(past_groups):
        past_own = past_groups[past_name]
        past_share = ratio_bp_or_none(len(past_own), len(past_period))
        past_mean = total_of(past_own, "temperature_mdeg") // len(past_own) if past_own else None
        past_live_n = sum(1 for r in past_own if r["status"] in ("planned", "running"))
        past_p_own_total = total_of(past_own, "temperature_mdeg")
        past_sec_own_total = total_of(past_own, "hold_seconds")
        past_cells[past_name] = {
            "past_count": len(past_own), "past_share_bp": past_share,
            "past_temperature_mdeg_total": past_p_own_total,
            "past_hold_seconds_total": past_sec_own_total,
            "past_by_status": count_by(past_own, "status"),
            "past_codes": sorted(str(r["code"]) for r in past_own),
            "past_temperature_mdeg_mean": past_mean, "past_live": past_live_n,
        }  # fmt: skip
    past_tot0 = total_of(past_period, "temperature_mdeg")
    past_tot1 = total_of(past_period, "hold_seconds")
    past_tot2 = total_of(past_period, "volume_ml")
    past_ranked = sorted(
        past_period, key=lambda r: (-int_field(r, "temperature_mdeg"), str(r["code"]))
    )
    past_days = sorted(d for r in past_period if (d := past_day(r, "run_on")))
    past_weekend = sum(1 for d in past_days if d.weekday() >= 5)
    past_lags = [
        int_field(r, "hold_seconds") - int_field(r, "temperature_mdeg") for r in past_period
    ]
    past_matrix = {
        f"{g}|{st}": n
        for g in sorted(past_groups)
        for st, n in sorted(count_by(past_groups[g], "status").items())
    }
    past_p_dist = distribution(int_field(r, "temperature_mdeg") for r in past_period)
    past_sec_dist = distribution(int_field(r, "hold_seconds") for r in past_period)
    past_top = top_of({k: len(v) for k, v in past_groups.items()}, len(past_period), "past_rows")
    past_zero = sorted(str(r["code"]) for r in past_period if not int_field(r, "temperature_mdeg"))
    past_missing = sorted(str(r["code"]) for r in past_period if not r.get("operator_note"))
    past_with_n = sum(1 for r in past_period if r.get("operator_note"))
    past_with_bp = ratio_bp_or_none(past_with_n, len(past_period))
    past_per_bp = ratio_bp_or_none(past_tot1, past_tot0)
    past_lag_dist = distribution(past_lags)
    past_span = (past_days[-1] - past_days[0]).days if len(past_days) > 1 else None
    past_live_bp = ratio_bp_or_none(len(past_live), len(past_period))
    past_largest = str(past_ranked[0]["code"]) if past_ranked else None
    past_smallest = str(past_ranked[-1]["code"]) if past_ranked else None
    past_earliest = past_days[0].isoformat() if past_days else None
    past_latest = past_days[-1].isoformat() if past_days else None
    return {
        "past_period_count": len(past_period), "past_all_count": len(past_all),
        "past_by_status": count_by(past_period, "status"), "past_live_count": len(past_live),
        "past_closed_count": len(past_closed), "past_live_bp": past_live_bp,
        "past_temperature_mdeg_total": past_tot0, "past_hold_seconds_total": past_tot1,
        "past_volume_ml_total": past_tot2, "past_temperature_mdeg_distribution": past_p_dist,
        "past_hold_seconds_distribution": past_sec_dist, "past_lag_distribution": past_lag_dist,
        "past_weekend_count": past_weekend, "past_distinct_method": len(past_groups),
        "past_top_method": past_top, "past_largest": past_largest, "past_smallest": past_smallest,
        "past_zero_temperature_mdeg": past_zero, "past_missing_operator_note": past_missing,
        "past_with_operator_note_bp": past_with_bp, "past_earliest": past_earliest,
        "past_latest": past_latest, "past_span_days": past_span,
        "past_hold_seconds_per_temperature_mdeg_bp": past_per_bp,
        "past_live_codes": sorted(str(r["code"]) for r in past_live),
        "past_closed_codes": sorted(str(r["code"]) for r in past_closed),
        "past_status_matrix": past_matrix, "by_method": past_cells,
    }  # fmt: skip


def sculture_cells(
    sculture_all: list[Record], sculture_start: date, sculture_end: date
) -> dict[str, object]:
    sculture_period = [
        r for r in sculture_all if _in(sculture_day(r, "received_on"), sculture_start, sculture_end)
    ]
    sculture_live = [r for r in sculture_period if r["status"] in ("active",)]
    sculture_closed = [
        r for r in sculture_period if r["status"] in ("expired", "used_up", "archived")
    ]
    sculture_groups = grouped_by(sculture_period, "supplier_name")
    sculture_cells: dict[str, dict[str, object]] = {}
    for sculture_name in sorted(sculture_groups):
        sculture_own = sculture_groups[sculture_name]
        sculture_share = ratio_bp_or_none(len(sculture_own), len(sculture_period))
        sculture_mean = (
            total_of(sculture_own, "doses") // len(sculture_own) if sculture_own else None
        )
        sculture_live_n = sum(1 for r in sculture_own if r["status"] in ("active",))
        sculture_p_own_total = total_of(sculture_own, "doses")
        sculture_cells[sculture_name] = {
            "sculture_count": len(sculture_own), "sculture_share_bp": sculture_share,
            "sculture_doses_total": sculture_p_own_total, "sculture_own_count": len(sculture_own),
            "sculture_by_status": count_by(sculture_own, "status"),
            "sculture_codes": sorted(str(r["code"]) for r in sculture_own),
            "sculture_doses_mean": sculture_mean, "sculture_live": sculture_live_n,
        }  # fmt: skip
    sculture_tot0 = total_of(sculture_period, "doses")
    sculture_ranked = sorted(
        sculture_period, key=lambda r: (-int_field(r, "doses"), str(r["code"]))
    )
    sculture_days = sorted(d for r in sculture_period if (d := sculture_day(r, "received_on")))
    sculture_weekend = sum(1 for d in sculture_days if d.weekday() >= 5)
    sculture_lags = [
        (a - b).days
        for r in sculture_period
        if (a := sculture_day(r, "expires_on")) and (b := sculture_day(r, "received_on"))
    ]
    sculture_matrix = {
        f"{g}|{st}": n
        for g in sorted(sculture_groups)
        for st, n in sorted(count_by(sculture_groups[g], "status").items())
    }
    sculture_p_dist = distribution(int_field(r, "doses") for r in sculture_period)
    sculture_top = top_of(
        {k: len(v) for k, v in sculture_groups.items()}, len(sculture_period), "sculture_rows"
    )
    sculture_zero = sorted(str(r["code"]) for r in sculture_period if not int_field(r, "doses"))
    sculture_missing = sorted(str(r["code"]) for r in sculture_period if not r.get("strain"))
    sculture_with_n = sum(1 for r in sculture_period if r.get("strain"))
    sculture_with_bp = ratio_bp_or_none(sculture_with_n, len(sculture_period))
    sculture_lag_dist = distribution(sculture_lags)
    sculture_span = (sculture_days[-1] - sculture_days[0]).days if len(sculture_days) > 1 else None
    sculture_live_bp = ratio_bp_or_none(len(sculture_live), len(sculture_period))
    sculture_largest = str(sculture_ranked[0]["code"]) if sculture_ranked else None
    sculture_smallest = str(sculture_ranked[-1]["code"]) if sculture_ranked else None
    sculture_earliest = sculture_days[0].isoformat() if sculture_days else None
    sculture_latest = sculture_days[-1].isoformat() if sculture_days else None
    return {
        "sculture_period_count": len(sculture_period), "sculture_all_count": len(sculture_all),
        "sculture_by_status": count_by(sculture_period, "status"),
        "sculture_live_count": len(sculture_live), "sculture_closed_count": len(sculture_closed),
        "sculture_live_bp": sculture_live_bp, "sculture_doses_total": sculture_tot0,
        "sculture_doses_distribution": sculture_p_dist,
        "sculture_lag_distribution": sculture_lag_dist,
        "sculture_weekend_count": sculture_weekend,
        "sculture_distinct_supplier_name": len(sculture_groups),
        "sculture_top_supplier_name": sculture_top, "sculture_largest": sculture_largest,
        "sculture_smallest": sculture_smallest, "sculture_zero_doses": sculture_zero,
        "sculture_missing_strain": sculture_missing, "sculture_with_strain_bp": sculture_with_bp,
        "sculture_earliest": sculture_earliest, "sculture_latest": sculture_latest,
        "sculture_span_days": sculture_span,
        "sculture_live_codes": sorted(str(r["code"]) for r in sculture_live),
        "sculture_closed_codes": sorted(str(r["code"]) for r in sculture_closed),
        "sculture_status_matrix": sculture_matrix, "by_supplier_name": sculture_cells,
    }  # fmt: skip


def rlot_cells(rlot_all: list[Record], rlot_start: date, rlot_end: date) -> dict[str, object]:
    rlot_period = [r for r in rlot_all if _in(rlot_day(r, "received_on"), rlot_start, rlot_end)]
    rlot_live = [r for r in rlot_period if r["status"] in ("active",)]
    rlot_closed = [r for r in rlot_period if r["status"] in ("expired", "used_up", "archived")]
    rlot_groups = grouped_by(rlot_period, "source")
    rlot_cells: dict[str, dict[str, object]] = {}
    for rlot_name in sorted(rlot_groups):
        rlot_own = rlot_groups[rlot_name]
        rlot_share = ratio_bp_or_none(len(rlot_own), len(rlot_period))
        rlot_mean = total_of(rlot_own, "strength_imcu") // len(rlot_own) if rlot_own else None
        rlot_live_n = sum(1 for r in rlot_own if r["status"] in ("active",))
        rlot_p_own_total = total_of(rlot_own, "strength_imcu")
        rlot_sec_own_total = total_of(rlot_own, "remaining_ml")
        rlot_cells[rlot_name] = {
            "rlot_count": len(rlot_own), "rlot_share_bp": rlot_share,
            "rlot_strength_imcu_total": rlot_p_own_total,
            "rlot_remaining_ml_total": rlot_sec_own_total,
            "rlot_by_status": count_by(rlot_own, "status"),
            "rlot_codes": sorted(str(r["code"]) for r in rlot_own),
            "rlot_strength_imcu_mean": rlot_mean, "rlot_live": rlot_live_n,
        }  # fmt: skip
    rlot_tot0 = total_of(rlot_period, "strength_imcu")
    rlot_tot1 = total_of(rlot_period, "remaining_ml")
    rlot_ranked = sorted(
        rlot_period, key=lambda r: (-int_field(r, "strength_imcu"), str(r["code"]))
    )
    rlot_days = sorted(d for r in rlot_period if (d := rlot_day(r, "received_on")))
    rlot_weekend = sum(1 for d in rlot_days if d.weekday() >= 5)
    rlot_lags = [
        (a - b).days
        for r in rlot_period
        if (a := rlot_day(r, "expires_on")) and (b := rlot_day(r, "received_on"))
    ]
    rlot_matrix = {
        f"{g}|{st}": n
        for g in sorted(rlot_groups)
        for st, n in sorted(count_by(rlot_groups[g], "status").items())
    }
    rlot_p_dist = distribution(int_field(r, "strength_imcu") for r in rlot_period)
    rlot_sec_dist = distribution(int_field(r, "remaining_ml") for r in rlot_period)
    rlot_top = top_of({k: len(v) for k, v in rlot_groups.items()}, len(rlot_period), "rlot_rows")
    rlot_zero = sorted(str(r["code"]) for r in rlot_period if not int_field(r, "strength_imcu"))
    rlot_per_bp = ratio_bp_or_none(rlot_tot1, rlot_tot0)
    rlot_lag_dist = distribution(rlot_lags)
    rlot_span = (rlot_days[-1] - rlot_days[0]).days if len(rlot_days) > 1 else None
    rlot_live_bp = ratio_bp_or_none(len(rlot_live), len(rlot_period))
    rlot_largest = str(rlot_ranked[0]["code"]) if rlot_ranked else None
    rlot_smallest = str(rlot_ranked[-1]["code"]) if rlot_ranked else None
    rlot_earliest = rlot_days[0].isoformat() if rlot_days else None
    rlot_latest = rlot_days[-1].isoformat() if rlot_days else None
    return {
        "rlot_period_count": len(rlot_period), "rlot_all_count": len(rlot_all),
        "rlot_by_status": count_by(rlot_period, "status"), "rlot_live_count": len(rlot_live),
        "rlot_closed_count": len(rlot_closed), "rlot_live_bp": rlot_live_bp,
        "rlot_strength_imcu_total": rlot_tot0, "rlot_remaining_ml_total": rlot_tot1,
        "rlot_strength_imcu_distribution": rlot_p_dist,
        "rlot_remaining_ml_distribution": rlot_sec_dist, "rlot_lag_distribution": rlot_lag_dist,
        "rlot_weekend_count": rlot_weekend, "rlot_distinct_source": len(rlot_groups),
        "rlot_top_source": rlot_top, "rlot_largest": rlot_largest, "rlot_smallest": rlot_smallest,
        "rlot_zero_strength_imcu": rlot_zero, "rlot_earliest": rlot_earliest,
        "rlot_latest": rlot_latest, "rlot_span_days": rlot_span,
        "rlot_remaining_ml_per_strength_imcu_bp": rlot_per_bp,
        "rlot_live_codes": sorted(str(r["code"]) for r in rlot_live),
        "rlot_closed_codes": sorted(str(r["code"]) for r in rlot_closed),
        "rlot_status_matrix": rlot_matrix, "by_source": rlot_cells,
    }  # fmt: skip
