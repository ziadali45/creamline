"""Vats sections: cohort agreement cells."""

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


def vbatch_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # vat_batch dates


def mstep_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # make_step dates


def clossrecord_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # curd_loss_record dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def vbatch_cells(
    vbatch_all: list[Record], vbatch_start: date, vbatch_end: date
) -> dict[str, object]:
    vbatch_period = [
        r for r in vbatch_all if _in(vbatch_day(r, "started_on"), vbatch_start, vbatch_end)
    ]
    vbatch_live = [
        r
        for r in vbatch_period
        if r["status"] in ("filling", "ripening", "cutting", "cooking", "draining")
    ]
    vbatch_closed = [r for r in vbatch_period if r["status"] in ("completed", "abandoned")]
    vbatch_groups = grouped_by(vbatch_period, "vat")
    vbatch_cells: dict[str, dict[str, object]] = {}
    for vbatch_name in sorted(vbatch_groups):
        vbatch_own = vbatch_groups[vbatch_name]
        vbatch_share = ratio_bp_or_none(len(vbatch_own), len(vbatch_period))
        vbatch_mean = (
            total_of(vbatch_own, "milk_volume_ml") // len(vbatch_own) if vbatch_own else None
        )
        vbatch_live_n = sum(
            1
            for r in vbatch_own
            if r["status"] in ("filling", "ripening", "cutting", "cooking", "draining")
        )
        vbatch_cells[vbatch_name] = {
            "vbatch_count": len(vbatch_own), "vbatch_share_bp": vbatch_share,
            "vbatch_milk_volume_ml_total": total_of(vbatch_own, "milk_volume_ml"),
            "vbatch_milk_fat_bp_total": total_of(vbatch_own, "milk_fat_bp"),
            "vbatch_by_status": count_by(vbatch_own, "status"),
            "vbatch_codes": sorted(str(r["code"]) for r in vbatch_own),
            "vbatch_milk_volume_ml_mean": vbatch_mean, "vbatch_live": vbatch_live_n,
        }  # fmt: skip
    vbatch_milk_volume_ml_total = total_of(vbatch_period, "milk_volume_ml")
    vbatch_milk_fat_bp_total = total_of(vbatch_period, "milk_fat_bp")
    vbatch_expected_yield_bp_total = total_of(vbatch_period, "expected_yield_bp")
    vbatch_ranked = sorted(
        vbatch_period, key=lambda r: (-int_field(r, "milk_volume_ml"), str(r["code"]))
    )
    vbatch_days = sorted(d for r in vbatch_period if (d := vbatch_day(r, "started_on")))
    vbatch_weekend = sum(1 for d in vbatch_days if d.weekday() >= 5)
    vbatch_lags = [
        int_field(r, "milk_fat_bp") - int_field(r, "milk_volume_ml") for r in vbatch_period
    ]
    vbatch_matrix = {
        f"{g}|{st}": n
        for g in sorted(vbatch_groups)
        for st, n in sorted(count_by(vbatch_groups[g], "status").items())
    }
    vbatch_p_dist = distribution(int_field(r, "milk_volume_ml") for r in vbatch_period)
    vbatch_sec_dist = distribution(int_field(r, "milk_fat_bp") for r in vbatch_period)
    vbatch_top = top_of(
        {k: len(v) for k, v in vbatch_groups.items()}, len(vbatch_period), "vbatch_rows"
    )
    vbatch_zero = sorted(
        str(r["code"]) for r in vbatch_period if not int_field(r, "milk_volume_ml")
    )
    vbatch_per_bp = ratio_bp_or_none(vbatch_milk_fat_bp_total, vbatch_milk_volume_ml_total)
    vbatch_lag_dist = distribution(vbatch_lags)
    vbatch_span = (vbatch_days[-1] - vbatch_days[0]).days if len(vbatch_days) > 1 else None
    vbatch_live_bp = ratio_bp_or_none(len(vbatch_live), len(vbatch_period))
    vbatch_largest = str(vbatch_ranked[0]["code"]) if vbatch_ranked else None
    vbatch_smallest = str(vbatch_ranked[-1]["code"]) if vbatch_ranked else None
    vbatch_earliest = vbatch_days[0].isoformat() if vbatch_days else None
    vbatch_latest = vbatch_days[-1].isoformat() if vbatch_days else None
    return {
        "vbatch_period_count": len(vbatch_period), "vbatch_all_count": len(vbatch_all),
        "vbatch_by_status": count_by(vbatch_period, "status"),
        "vbatch_live_count": len(vbatch_live), "vbatch_closed_count": len(vbatch_closed),
        "vbatch_live_bp": vbatch_live_bp,
        "vbatch_milk_volume_ml_total": vbatch_milk_volume_ml_total,
        "vbatch_milk_fat_bp_total": vbatch_milk_fat_bp_total,
        "vbatch_expected_yield_bp_total": vbatch_expected_yield_bp_total,
        "vbatch_milk_volume_ml_distribution": vbatch_p_dist,
        "vbatch_milk_fat_bp_distribution": vbatch_sec_dist,
        "vbatch_lag_distribution": vbatch_lag_dist, "vbatch_weekend_count": vbatch_weekend,
        "vbatch_distinct_vat": len(vbatch_groups), "vbatch_top_vat": vbatch_top,
        "vbatch_largest": vbatch_largest, "vbatch_smallest": vbatch_smallest,
        "vbatch_zero_milk_volume_ml": vbatch_zero, "vbatch_earliest": vbatch_earliest,
        "vbatch_latest": vbatch_latest, "vbatch_span_days": vbatch_span,
        "vbatch_milk_fat_bp_per_milk_volume_ml_bp": vbatch_per_bp,
        "vbatch_live_codes": sorted(str(r["code"]) for r in vbatch_live),
        "vbatch_closed_codes": sorted(str(r["code"]) for r in vbatch_closed),
        "vbatch_status_matrix": vbatch_matrix, "by_vat": vbatch_cells,
    }  # fmt: skip


def mstep_cells(mstep_all: list[Record], mstep_start: date, mstep_end: date) -> dict[str, object]:
    mstep_period = list(mstep_all)  # no cohort date recorded
    mstep_live = [r for r in mstep_period if r["status"] in ("pending",)]
    mstep_closed = [r for r in mstep_period if r["status"] in ("done", "skipped")]
    mstep_groups = grouped_by(mstep_period, "sheet")
    mstep_cells: dict[str, dict[str, object]] = {}
    for mstep_name in sorted(mstep_groups):
        mstep_own = mstep_groups[mstep_name]
        mstep_share = ratio_bp_or_none(len(mstep_own), len(mstep_period))
        mstep_mean = total_of(mstep_own, "sequence") // len(mstep_own) if mstep_own else None
        mstep_live_n = sum(1 for r in mstep_own if r["status"] in ("pending",))
        mstep_cells[mstep_name] = {
            "mstep_count": len(mstep_own), "mstep_share_bp": mstep_share,
            "mstep_sequence_total": total_of(mstep_own, "sequence"),
            "mstep_planned_minutes_total": total_of(mstep_own, "planned_minutes"),
            "mstep_by_status": count_by(mstep_own, "status"),
            "mstep_codes": sorted(str(r["code"]) for r in mstep_own),
            "mstep_sequence_mean": mstep_mean, "mstep_live": mstep_live_n,
        }  # fmt: skip
    mstep_sequence_total = total_of(mstep_period, "sequence")
    mstep_planned_minutes_total = total_of(mstep_period, "planned_minutes")
    mstep_actual_minutes_total = total_of(mstep_period, "actual_minutes")
    mstep_ranked = sorted(mstep_period, key=lambda r: (-int_field(r, "sequence"), str(r["code"])))
    mstep_days: list[date] = []
    mstep_weekend = 0
    mstep_lags = [int_field(r, "planned_minutes") - int_field(r, "sequence") for r in mstep_period]
    mstep_matrix = {
        f"{g}|{st}": n
        for g in sorted(mstep_groups)
        for st, n in sorted(count_by(mstep_groups[g], "status").items())
    }
    mstep_p_dist = distribution(int_field(r, "sequence") for r in mstep_period)
    mstep_sec_dist = distribution(int_field(r, "planned_minutes") for r in mstep_period)
    mstep_top = top_of(
        {k: len(v) for k, v in mstep_groups.items()}, len(mstep_period), "mstep_rows"
    )
    mstep_zero = sorted(str(r["code"]) for r in mstep_period if not int_field(r, "sequence"))
    mstep_missing = sorted(str(r["code"]) for r in mstep_period if not r.get("temperature_mdeg"))
    mstep_with_n = sum(1 for r in mstep_period if r.get("temperature_mdeg"))
    mstep_with_bp = ratio_bp_or_none(mstep_with_n, len(mstep_period))
    mstep_per_bp = ratio_bp_or_none(mstep_planned_minutes_total, mstep_sequence_total)
    mstep_lag_dist = distribution(mstep_lags)
    mstep_span = (mstep_days[-1] - mstep_days[0]).days if len(mstep_days) > 1 else None
    mstep_live_bp = ratio_bp_or_none(len(mstep_live), len(mstep_period))
    mstep_largest = str(mstep_ranked[0]["code"]) if mstep_ranked else None
    mstep_smallest = str(mstep_ranked[-1]["code"]) if mstep_ranked else None
    mstep_earliest = mstep_days[0].isoformat() if mstep_days else None
    mstep_latest = mstep_days[-1].isoformat() if mstep_days else None
    return {
        "mstep_period_count": len(mstep_period), "mstep_all_count": len(mstep_all),
        "mstep_by_status": count_by(mstep_period, "status"), "mstep_live_count": len(mstep_live),
        "mstep_closed_count": len(mstep_closed), "mstep_live_bp": mstep_live_bp,
        "mstep_sequence_total": mstep_sequence_total,
        "mstep_planned_minutes_total": mstep_planned_minutes_total,
        "mstep_actual_minutes_total": mstep_actual_minutes_total,
        "mstep_sequence_distribution": mstep_p_dist,
        "mstep_planned_minutes_distribution": mstep_sec_dist,
        "mstep_lag_distribution": mstep_lag_dist, "mstep_weekend_count": mstep_weekend,
        "mstep_distinct_sheet": len(mstep_groups), "mstep_top_sheet": mstep_top,
        "mstep_largest": mstep_largest, "mstep_smallest": mstep_smallest,
        "mstep_zero_sequence": mstep_zero, "mstep_missing_temperature_mdeg": mstep_missing,
        "mstep_with_temperature_mdeg_bp": mstep_with_bp, "mstep_earliest": mstep_earliest,
        "mstep_latest": mstep_latest, "mstep_span_days": mstep_span,
        "mstep_planned_minutes_per_sequence_bp": mstep_per_bp,
        "mstep_live_codes": sorted(str(r["code"]) for r in mstep_live),
        "mstep_closed_codes": sorted(str(r["code"]) for r in mstep_closed),
        "mstep_status_matrix": mstep_matrix, "by_sheet": mstep_cells,
    }  # fmt: skip


def clossrecord_cells(
    clossrecord_all: list[Record], clossrecord_start: date, clossrecord_end: date
) -> dict[str, object]:
    clossrecord_period = [
        r
        for r in clossrecord_all
        if _in(clossrecord_day(r, "recorded_on"), clossrecord_start, clossrecord_end)
    ]
    clossrecord_live = [r for r in clossrecord_period if r["status"] in ("logged",)]
    clossrecord_closed = [r for r in clossrecord_period if r["status"] in ("confirmed", "void")]
    clossrecord_groups = grouped_by(clossrecord_period, "stage")
    clossrecord_cells: dict[str, dict[str, object]] = {}
    for clossrecord_name in sorted(clossrecord_groups):
        clossrecord_own = clossrecord_groups[clossrecord_name]
        clossrecord_share = ratio_bp_or_none(len(clossrecord_own), len(clossrecord_period))
        clossrecord_mean = (
            total_of(clossrecord_own, "lost_grams") // len(clossrecord_own)
            if clossrecord_own
            else None
        )
        clossrecord_live_n = sum(1 for r in clossrecord_own if r["status"] in ("logged",))
        clossrecord_cells[clossrecord_name] = {
            "clossrecord_count": len(clossrecord_own), "clossrecord_share_bp": clossrecord_share,
            "clossrecord_lost_grams_total": total_of(clossrecord_own, "lost_grams"),
            "clossrecord_recovered_grams_total": total_of(clossrecord_own, "recovered_grams"),
            "clossrecord_by_status": count_by(clossrecord_own, "status"),
            "clossrecord_codes": sorted(str(r["code"]) for r in clossrecord_own),
            "clossrecord_lost_grams_mean": clossrecord_mean,
            "clossrecord_live": clossrecord_live_n,
        }  # fmt: skip
    clossrecord_lost_grams_total = total_of(clossrecord_period, "lost_grams")
    clossrecord_recovered_grams_total = total_of(clossrecord_period, "recovered_grams")
    clossrecord_ranked = sorted(
        clossrecord_period, key=lambda r: (-int_field(r, "lost_grams"), str(r["code"]))
    )
    clossrecord_days = sorted(
        d for r in clossrecord_period if (d := clossrecord_day(r, "recorded_on"))
    )
    clossrecord_weekend = sum(1 for d in clossrecord_days if d.weekday() >= 5)
    clossrecord_lags = [
        int_field(r, "recovered_grams") - int_field(r, "lost_grams") for r in clossrecord_period
    ]
    clossrecord_matrix = {
        f"{g}|{st}": n
        for g in sorted(clossrecord_groups)
        for st, n in sorted(count_by(clossrecord_groups[g], "status").items())
    }
    clossrecord_p_dist = distribution(int_field(r, "lost_grams") for r in clossrecord_period)
    clossrecord_sec_dist = distribution(int_field(r, "recovered_grams") for r in clossrecord_period)
    clossrecord_top = top_of(
        {k: len(v) for k, v in clossrecord_groups.items()},
        len(clossrecord_period),
        "clossrecord_rows",
    )
    clossrecord_zero = sorted(
        str(r["code"]) for r in clossrecord_period if not int_field(r, "lost_grams")
    )
    clossrecord_missing = sorted(str(r["code"]) for r in clossrecord_period if not r.get("notes"))
    clossrecord_with_n = sum(1 for r in clossrecord_period if r.get("notes"))
    clossrecord_with_bp = ratio_bp_or_none(clossrecord_with_n, len(clossrecord_period))
    clossrecord_per_bp = ratio_bp_or_none(
        clossrecord_recovered_grams_total, clossrecord_lost_grams_total
    )
    clossrecord_lag_dist = distribution(clossrecord_lags)
    clossrecord_span = (
        (clossrecord_days[-1] - clossrecord_days[0]).days if len(clossrecord_days) > 1 else None
    )
    clossrecord_live_bp = ratio_bp_or_none(len(clossrecord_live), len(clossrecord_period))
    clossrecord_largest = str(clossrecord_ranked[0]["code"]) if clossrecord_ranked else None
    clossrecord_smallest = str(clossrecord_ranked[-1]["code"]) if clossrecord_ranked else None
    clossrecord_earliest = clossrecord_days[0].isoformat() if clossrecord_days else None
    clossrecord_latest = clossrecord_days[-1].isoformat() if clossrecord_days else None
    return {
        "clossrecord_period_count": len(clossrecord_period),
        "clossrecord_all_count": len(clossrecord_all),
        "clossrecord_by_status": count_by(clossrecord_period, "status"),
        "clossrecord_live_count": len(clossrecord_live),
        "clossrecord_closed_count": len(clossrecord_closed),
        "clossrecord_live_bp": clossrecord_live_bp,
        "clossrecord_lost_grams_total": clossrecord_lost_grams_total,
        "clossrecord_recovered_grams_total": clossrecord_recovered_grams_total,
        "clossrecord_lost_grams_distribution": clossrecord_p_dist,
        "clossrecord_recovered_grams_distribution": clossrecord_sec_dist,
        "clossrecord_lag_distribution": clossrecord_lag_dist,
        "clossrecord_weekend_count": clossrecord_weekend,
        "clossrecord_distinct_stage": len(clossrecord_groups),
        "clossrecord_top_stage": clossrecord_top, "clossrecord_largest": clossrecord_largest,
        "clossrecord_smallest": clossrecord_smallest,
        "clossrecord_zero_lost_grams": clossrecord_zero,
        "clossrecord_missing_notes": clossrecord_missing,
        "clossrecord_with_notes_bp": clossrecord_with_bp,
        "clossrecord_earliest": clossrecord_earliest, "clossrecord_latest": clossrecord_latest,
        "clossrecord_span_days": clossrecord_span,
        "clossrecord_recovered_grams_per_lost_grams_bp": clossrecord_per_bp,
        "clossrecord_live_codes": sorted(str(r["code"]) for r in clossrecord_live),
        "clossrecord_closed_codes": sorted(str(r["code"]) for r in clossrecord_closed),
        "clossrecord_status_matrix": clossrecord_matrix, "by_stage": clossrecord_cells,
    }  # fmt: skip
