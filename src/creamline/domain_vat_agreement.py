"""Vats agreement: cohort agreement cells."""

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


def wqualitysample_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # whey_quality_sample dates


def vturnaround_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # vat_turnaround dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def wqualitysample_cells(
    wqualitysample_all: list[Record], wqualitysample_start: date, wqualitysample_end: date
) -> dict[str, object]:
    wqualitysample_period = [
        r
        for r in wqualitysample_all
        if _in(wqualitysample_day(r, "sampled_on"), wqualitysample_start, wqualitysample_end)
    ]
    wqualitysample_live = [r for r in wqualitysample_period if r["status"] in ("sampled", "held")]
    wqualitysample_closed = [
        r for r in wqualitysample_period if r["status"] in ("cleared", "disposed")
    ]
    wqualitysample_groups = grouped_by(wqualitysample_period, "disposition")
    wqualitysample_cells: dict[str, dict[str, object]] = {}
    for wqualitysample_name in sorted(wqualitysample_groups):
        wqualitysample_own = wqualitysample_groups[wqualitysample_name]
        wqualitysample_share = ratio_bp_or_none(len(wqualitysample_own), len(wqualitysample_period))
        wqualitysample_mean = (
            total_of(wqualitysample_own, "fat_bp") // len(wqualitysample_own)
            if wqualitysample_own
            else None
        )
        wqualitysample_live_n = sum(
            1 for r in wqualitysample_own if r["status"] in ("sampled", "held")
        )
        wqualitysample_cells[wqualitysample_name] = {
            "wqualitysample_count": len(wqualitysample_own),
            "wqualitysample_share_bp": wqualitysample_share,
            "wqualitysample_fat_bp_total": total_of(wqualitysample_own, "fat_bp"),
            "wqualitysample_protein_bp_total": total_of(wqualitysample_own, "protein_bp"),
            "wqualitysample_by_status": count_by(wqualitysample_own, "status"),
            "wqualitysample_codes": sorted(str(r["code"]) for r in wqualitysample_own),
            "wqualitysample_fat_bp_mean": wqualitysample_mean,
            "wqualitysample_live": wqualitysample_live_n,
        }  # fmt: skip
    wqualitysample_fat_bp_total = total_of(wqualitysample_period, "fat_bp")
    wqualitysample_protein_bp_total = total_of(wqualitysample_period, "protein_bp")
    wqualitysample_ranked = sorted(
        wqualitysample_period, key=lambda r: (-int_field(r, "fat_bp"), str(r["code"]))
    )
    wqualitysample_days = sorted(
        d for r in wqualitysample_period if (d := wqualitysample_day(r, "sampled_on"))
    )
    wqualitysample_weekend = sum(1 for d in wqualitysample_days if d.weekday() >= 5)
    wqualitysample_lags = [
        int_field(r, "protein_bp") - int_field(r, "fat_bp") for r in wqualitysample_period
    ]
    wqualitysample_matrix = {
        f"{g}|{st}": n
        for g in sorted(wqualitysample_groups)
        for st, n in sorted(count_by(wqualitysample_groups[g], "status").items())
    }
    wqualitysample_p_dist = distribution(int_field(r, "fat_bp") for r in wqualitysample_period)
    wqualitysample_sec_dist = distribution(
        int_field(r, "protein_bp") for r in wqualitysample_period
    )
    wqualitysample_top = top_of(
        {k: len(v) for k, v in wqualitysample_groups.items()},
        len(wqualitysample_period),
        "wqualitysample_rows",
    )
    wqualitysample_zero = sorted(
        str(r["code"]) for r in wqualitysample_period if not int_field(r, "fat_bp")
    )
    wqualitysample_missing = sorted(
        str(r["code"]) for r in wqualitysample_period if not r.get("ph_milli")
    )
    wqualitysample_with_n = sum(1 for r in wqualitysample_period if r.get("ph_milli"))
    wqualitysample_with_bp = ratio_bp_or_none(wqualitysample_with_n, len(wqualitysample_period))
    wqualitysample_per_bp = ratio_bp_or_none(
        wqualitysample_protein_bp_total, wqualitysample_fat_bp_total
    )
    wqualitysample_lag_dist = distribution(wqualitysample_lags)
    wqualitysample_span = (
        (wqualitysample_days[-1] - wqualitysample_days[0]).days
        if len(wqualitysample_days) > 1
        else None
    )
    wqualitysample_live_bp = ratio_bp_or_none(len(wqualitysample_live), len(wqualitysample_period))
    wqualitysample_largest = (
        str(wqualitysample_ranked[0]["code"]) if wqualitysample_ranked else None
    )
    wqualitysample_smallest = (
        str(wqualitysample_ranked[-1]["code"]) if wqualitysample_ranked else None
    )
    wqualitysample_earliest = wqualitysample_days[0].isoformat() if wqualitysample_days else None
    wqualitysample_latest = wqualitysample_days[-1].isoformat() if wqualitysample_days else None
    return {
        "wqualitysample_period_count": len(wqualitysample_period),
        "wqualitysample_all_count": len(wqualitysample_all),
        "wqualitysample_by_status": count_by(wqualitysample_period, "status"),
        "wqualitysample_live_count": len(wqualitysample_live),
        "wqualitysample_closed_count": len(wqualitysample_closed),
        "wqualitysample_live_bp": wqualitysample_live_bp,
        "wqualitysample_fat_bp_total": wqualitysample_fat_bp_total,
        "wqualitysample_protein_bp_total": wqualitysample_protein_bp_total,
        "wqualitysample_fat_bp_distribution": wqualitysample_p_dist,
        "wqualitysample_protein_bp_distribution": wqualitysample_sec_dist,
        "wqualitysample_lag_distribution": wqualitysample_lag_dist,
        "wqualitysample_weekend_count": wqualitysample_weekend,
        "wqualitysample_distinct_disposition": len(wqualitysample_groups),
        "wqualitysample_top_disposition": wqualitysample_top,
        "wqualitysample_largest": wqualitysample_largest,
        "wqualitysample_smallest": wqualitysample_smallest,
        "wqualitysample_zero_fat_bp": wqualitysample_zero,
        "wqualitysample_missing_ph_milli": wqualitysample_missing,
        "wqualitysample_with_ph_milli_bp": wqualitysample_with_bp,
        "wqualitysample_earliest": wqualitysample_earliest,
        "wqualitysample_latest": wqualitysample_latest,
        "wqualitysample_span_days": wqualitysample_span,
        "wqualitysample_protein_bp_per_fat_bp_bp": wqualitysample_per_bp,
        "wqualitysample_live_codes": sorted(str(r["code"]) for r in wqualitysample_live),
        "wqualitysample_closed_codes": sorted(str(r["code"]) for r in wqualitysample_closed),
        "wqualitysample_status_matrix": wqualitysample_matrix,
        "by_disposition": wqualitysample_cells,
    }  # fmt: skip


def vturnaround_cells(
    vturnaround_all: list[Record], vturnaround_start: date, vturnaround_end: date
) -> dict[str, object]:
    vturnaround_period = [
        r
        for r in vturnaround_all
        if _in(vturnaround_day(r, "drained_on"), vturnaround_start, vturnaround_end)
    ]
    vturnaround_live = [r for r in vturnaround_period if r["status"] in ("logged",)]
    vturnaround_closed = [r for r in vturnaround_period if r["status"] in ("reviewed", "void")]
    vturnaround_groups = grouped_by(vturnaround_period, "vat")
    vturnaround_cells: dict[str, dict[str, object]] = {}
    for vturnaround_name in sorted(vturnaround_groups):
        vturnaround_own = vturnaround_groups[vturnaround_name]
        vturnaround_share = ratio_bp_or_none(len(vturnaround_own), len(vturnaround_period))
        vturnaround_mean = (
            total_of(vturnaround_own, "downtime_minutes") // len(vturnaround_own)
            if vturnaround_own
            else None
        )
        vturnaround_live_n = sum(1 for r in vturnaround_own if r["status"] in ("logged",))
        vturnaround_cells[vturnaround_name] = {
            "vturnaround_count": len(vturnaround_own), "vturnaround_share_bp": vturnaround_share,
            "vturnaround_downtime_minutes_total": total_of(vturnaround_own, "downtime_minutes"),
            "vturnaround_own_count": len(vturnaround_own),
            "vturnaround_by_status": count_by(vturnaround_own, "status"),
            "vturnaround_codes": sorted(str(r["code"]) for r in vturnaround_own),
            "vturnaround_downtime_minutes_mean": vturnaround_mean,
            "vturnaround_live": vturnaround_live_n,
        }  # fmt: skip
    vturnaround_downtime_minutes_total = total_of(vturnaround_period, "downtime_minutes")
    vturnaround_ranked = sorted(
        vturnaround_period, key=lambda r: (-int_field(r, "downtime_minutes"), str(r["code"]))
    )
    vturnaround_days = sorted(
        d for r in vturnaround_period if (d := vturnaround_day(r, "drained_on"))
    )
    vturnaround_weekend = sum(1 for d in vturnaround_days if d.weekday() >= 5)
    vturnaround_lags = [
        (a - b).days
        for r in vturnaround_period
        if (a := vturnaround_day(r, "cleaned_on")) and (b := vturnaround_day(r, "drained_on"))
    ]
    vturnaround_matrix = {
        f"{g}|{st}": n
        for g in sorted(vturnaround_groups)
        for st, n in sorted(count_by(vturnaround_groups[g], "status").items())
    }
    vturnaround_p_dist = distribution(int_field(r, "downtime_minutes") for r in vturnaround_period)
    vturnaround_top = top_of(
        {k: len(v) for k, v in vturnaround_groups.items()},
        len(vturnaround_period),
        "vturnaround_rows",
    )
    vturnaround_zero = sorted(
        str(r["code"]) for r in vturnaround_period if not int_field(r, "downtime_minutes")
    )
    vturnaround_missing = sorted(
        str(r["code"]) for r in vturnaround_period if not r.get("next_fill_on")
    )
    vturnaround_with_n = sum(1 for r in vturnaround_period if r.get("next_fill_on"))
    vturnaround_with_bp = ratio_bp_or_none(vturnaround_with_n, len(vturnaround_period))
    vturnaround_lag_dist = distribution(vturnaround_lags)
    vturnaround_span = (
        (vturnaround_days[-1] - vturnaround_days[0]).days if len(vturnaround_days) > 1 else None
    )
    vturnaround_live_bp = ratio_bp_or_none(len(vturnaround_live), len(vturnaround_period))
    vturnaround_largest = str(vturnaround_ranked[0]["code"]) if vturnaround_ranked else None
    vturnaround_smallest = str(vturnaround_ranked[-1]["code"]) if vturnaround_ranked else None
    vturnaround_earliest = vturnaround_days[0].isoformat() if vturnaround_days else None
    vturnaround_latest = vturnaround_days[-1].isoformat() if vturnaround_days else None
    return {
        "vturnaround_period_count": len(vturnaround_period),
        "vturnaround_all_count": len(vturnaround_all),
        "vturnaround_by_status": count_by(vturnaround_period, "status"),
        "vturnaround_live_count": len(vturnaround_live),
        "vturnaround_closed_count": len(vturnaround_closed),
        "vturnaround_live_bp": vturnaround_live_bp,
        "vturnaround_downtime_minutes_total": vturnaround_downtime_minutes_total,
        "vturnaround_downtime_minutes_distribution": vturnaround_p_dist,
        "vturnaround_lag_distribution": vturnaround_lag_dist,
        "vturnaround_weekend_count": vturnaround_weekend,
        "vturnaround_distinct_vat": len(vturnaround_groups),
        "vturnaround_top_vat": vturnaround_top, "vturnaround_largest": vturnaround_largest,
        "vturnaround_smallest": vturnaround_smallest,
        "vturnaround_zero_downtime_minutes": vturnaround_zero,
        "vturnaround_missing_next_fill_on": vturnaround_missing,
        "vturnaround_with_next_fill_on_bp": vturnaround_with_bp,
        "vturnaround_earliest": vturnaround_earliest, "vturnaround_latest": vturnaround_latest,
        "vturnaround_span_days": vturnaround_span,
        "vturnaround_live_codes": sorted(str(r["code"]) for r in vturnaround_live),
        "vturnaround_closed_codes": sorted(str(r["code"]) for r in vturnaround_closed),
        "vturnaround_status_matrix": vturnaround_matrix, "by_vat": vturnaround_cells,
    }  # fmt: skip
