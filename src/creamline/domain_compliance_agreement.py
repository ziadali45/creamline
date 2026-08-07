"""Compliance agreement: cohort agreement cells."""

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


def lproof_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # label_proof dates


def aswab_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # allergen_swab dates


def icheck_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # instrument_check dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def lproof_cells(
    lproof_all: list[Record], lproof_start: date, lproof_end: date
) -> dict[str, object]:
    lproof_period = [
        r for r in lproof_all if _in(lproof_day(r, "proofed_on"), lproof_start, lproof_end)
    ]
    lproof_live = [r for r in lproof_period if r["status"] in ("draft",)]
    lproof_closed = [r for r in lproof_period if r["status"] in ("approved", "rejected")]
    lproof_groups = grouped_by(lproof_period, "product_name")
    lproof_cells: dict[str, dict[str, object]] = {}
    for lproof_name in sorted(lproof_groups):
        lproof_own = lproof_groups[lproof_name]
        lproof_share = ratio_bp_or_none(len(lproof_own), len(lproof_period))
        lproof_mean = (
            total_of(lproof_own, "label_version") // len(lproof_own) if lproof_own else None
        )
        lproof_live_n = sum(1 for r in lproof_own if r["status"] in ("draft",))
        lproof_p_own_total = total_of(lproof_own, "label_version")
        lproof_cells[lproof_name] = {
            "lproof_count": len(lproof_own), "lproof_share_bp": lproof_share,
            "lproof_label_version_total": lproof_p_own_total, "lproof_own_count": len(lproof_own),
            "lproof_by_status": count_by(lproof_own, "status"),
            "lproof_codes": sorted(str(r["code"]) for r in lproof_own),
            "lproof_label_version_mean": lproof_mean, "lproof_live": lproof_live_n,
        }  # fmt: skip
    lproof_tot0 = total_of(lproof_period, "label_version")
    lproof_ranked = sorted(
        lproof_period, key=lambda r: (-int_field(r, "label_version"), str(r["code"]))
    )
    lproof_days = sorted(d for r in lproof_period if (d := lproof_day(r, "proofed_on")))
    lproof_weekend = sum(1 for d in lproof_days if d.weekday() >= 5)
    lproof_lags = [
        int_field(r, "label_version") - int_field(r, "label_version") for r in lproof_period
    ]
    lproof_matrix = {
        f"{g}|{st}": n
        for g in sorted(lproof_groups)
        for st, n in sorted(count_by(lproof_groups[g], "status").items())
    }
    lproof_p_dist = distribution(int_field(r, "label_version") for r in lproof_period)
    lproof_top = top_of(
        {k: len(v) for k, v in lproof_groups.items()}, len(lproof_period), "lproof_rows"
    )
    lproof_zero = sorted(str(r["code"]) for r in lproof_period if not int_field(r, "label_version"))
    lproof_missing = sorted(str(r["code"]) for r in lproof_period if not r.get("proofed_by"))
    lproof_with_n = sum(1 for r in lproof_period if r.get("proofed_by"))
    lproof_with_bp = ratio_bp_or_none(lproof_with_n, len(lproof_period))
    lproof_lag_dist = distribution(lproof_lags)
    lproof_span = (lproof_days[-1] - lproof_days[0]).days if len(lproof_days) > 1 else None
    lproof_live_bp = ratio_bp_or_none(len(lproof_live), len(lproof_period))
    lproof_largest = str(lproof_ranked[0]["code"]) if lproof_ranked else None
    lproof_smallest = str(lproof_ranked[-1]["code"]) if lproof_ranked else None
    lproof_earliest = lproof_days[0].isoformat() if lproof_days else None
    lproof_latest = lproof_days[-1].isoformat() if lproof_days else None
    return {
        "lproof_period_count": len(lproof_period), "lproof_all_count": len(lproof_all),
        "lproof_by_status": count_by(lproof_period, "status"),
        "lproof_live_count": len(lproof_live), "lproof_closed_count": len(lproof_closed),
        "lproof_live_bp": lproof_live_bp, "lproof_label_version_total": lproof_tot0,
        "lproof_label_version_distribution": lproof_p_dist,
        "lproof_lag_distribution": lproof_lag_dist, "lproof_weekend_count": lproof_weekend,
        "lproof_distinct_product_name": len(lproof_groups), "lproof_top_product_name": lproof_top,
        "lproof_largest": lproof_largest, "lproof_smallest": lproof_smallest,
        "lproof_zero_label_version": lproof_zero, "lproof_missing_proofed_by": lproof_missing,
        "lproof_with_proofed_by_bp": lproof_with_bp, "lproof_earliest": lproof_earliest,
        "lproof_latest": lproof_latest, "lproof_span_days": lproof_span,
        "lproof_live_codes": sorted(str(r["code"]) for r in lproof_live),
        "lproof_closed_codes": sorted(str(r["code"]) for r in lproof_closed),
        "lproof_status_matrix": lproof_matrix, "by_product_name": lproof_cells,
    }  # fmt: skip


def aswab_cells(aswab_all: list[Record], aswab_start: date, aswab_end: date) -> dict[str, object]:
    aswab_period = [r for r in aswab_all if _in(aswab_day(r, "swabbed_on"), aswab_start, aswab_end)]
    aswab_live = [r for r in aswab_period if r["status"] in ("recorded",)]
    aswab_closed = [r for r in aswab_period if r["status"] in ("void",)]
    aswab_groups = grouped_by(aswab_period, "allergen")
    aswab_cells: dict[str, dict[str, object]] = {}
    for aswab_name in sorted(aswab_groups):
        aswab_own = aswab_groups[aswab_name]
        aswab_share = ratio_bp_or_none(len(aswab_own), len(aswab_period))
        aswab_mean = total_of(aswab_own, "version") // len(aswab_own) if aswab_own else None
        aswab_live_n = sum(1 for r in aswab_own if r["status"] in ("recorded",))
        aswab_p_own_total = total_of(aswab_own, "version")
        aswab_cells[aswab_name] = {
            "aswab_count": len(aswab_own), "aswab_share_bp": aswab_share,
            "aswab_version_total": aswab_p_own_total, "aswab_own_count": len(aswab_own),
            "aswab_by_status": count_by(aswab_own, "status"),
            "aswab_codes": sorted(str(r["code"]) for r in aswab_own),
            "aswab_version_mean": aswab_mean, "aswab_live": aswab_live_n,
        }  # fmt: skip
    aswab_tot0 = total_of(aswab_period, "version")
    aswab_ranked = sorted(aswab_period, key=lambda r: (-int_field(r, "version"), str(r["code"])))
    aswab_days = sorted(d for r in aswab_period if (d := aswab_day(r, "swabbed_on")))
    aswab_weekend = sum(1 for d in aswab_days if d.weekday() >= 5)
    aswab_lags = [int_field(r, "version") - int_field(r, "version") for r in aswab_period]
    aswab_matrix = {
        f"{g}|{st}": n
        for g in sorted(aswab_groups)
        for st, n in sorted(count_by(aswab_groups[g], "status").items())
    }
    aswab_p_dist = distribution(int_field(r, "version") for r in aswab_period)
    aswab_top = top_of(
        {k: len(v) for k, v in aswab_groups.items()}, len(aswab_period), "aswab_rows"
    )
    aswab_zero = sorted(str(r["code"]) for r in aswab_period if not int_field(r, "version"))
    aswab_missing = sorted(str(r["code"]) for r in aswab_period if not r.get("corrective_action"))
    aswab_with_n = sum(1 for r in aswab_period if r.get("corrective_action"))
    aswab_with_bp = ratio_bp_or_none(aswab_with_n, len(aswab_period))
    aswab_lag_dist = distribution(aswab_lags)
    aswab_span = (aswab_days[-1] - aswab_days[0]).days if len(aswab_days) > 1 else None
    aswab_live_bp = ratio_bp_or_none(len(aswab_live), len(aswab_period))
    aswab_largest = str(aswab_ranked[0]["code"]) if aswab_ranked else None
    aswab_smallest = str(aswab_ranked[-1]["code"]) if aswab_ranked else None
    aswab_earliest = aswab_days[0].isoformat() if aswab_days else None
    aswab_latest = aswab_days[-1].isoformat() if aswab_days else None
    return {
        "aswab_period_count": len(aswab_period), "aswab_all_count": len(aswab_all),
        "aswab_by_status": count_by(aswab_period, "status"), "aswab_live_count": len(aswab_live),
        "aswab_closed_count": len(aswab_closed), "aswab_live_bp": aswab_live_bp,
        "aswab_version_total": aswab_tot0, "aswab_version_distribution": aswab_p_dist,
        "aswab_lag_distribution": aswab_lag_dist, "aswab_weekend_count": aswab_weekend,
        "aswab_distinct_allergen": len(aswab_groups), "aswab_top_allergen": aswab_top,
        "aswab_largest": aswab_largest, "aswab_smallest": aswab_smallest,
        "aswab_zero_version": aswab_zero, "aswab_missing_corrective_action": aswab_missing,
        "aswab_with_corrective_action_bp": aswab_with_bp, "aswab_earliest": aswab_earliest,
        "aswab_latest": aswab_latest, "aswab_span_days": aswab_span,
        "aswab_live_codes": sorted(str(r["code"]) for r in aswab_live),
        "aswab_closed_codes": sorted(str(r["code"]) for r in aswab_closed),
        "aswab_status_matrix": aswab_matrix, "by_allergen": aswab_cells,
    }  # fmt: skip


def icheck_cells(
    icheck_all: list[Record], icheck_start: date, icheck_end: date
) -> dict[str, object]:
    icheck_period = [
        r for r in icheck_all if _in(icheck_day(r, "checked_on"), icheck_start, icheck_end)
    ]
    icheck_live = [r for r in icheck_period if r["status"] in ("recorded",)]
    icheck_closed = [r for r in icheck_period if r["status"] in ("void",)]
    icheck_groups = grouped_by(icheck_period, "instrument")
    icheck_cells: dict[str, dict[str, object]] = {}
    for icheck_name in sorted(icheck_groups):
        icheck_own = icheck_groups[icheck_name]
        icheck_share = ratio_bp_or_none(len(icheck_own), len(icheck_period))
        icheck_mean = (
            total_of(icheck_own, "reference_milli") // len(icheck_own) if icheck_own else None
        )
        icheck_live_n = sum(1 for r in icheck_own if r["status"] in ("recorded",))
        icheck_p_own_total = total_of(icheck_own, "reference_milli")
        icheck_sec_own_total = total_of(icheck_own, "reading_milli")
        icheck_cells[icheck_name] = {
            "icheck_count": len(icheck_own), "icheck_share_bp": icheck_share,
            "icheck_reference_milli_total": icheck_p_own_total,
            "icheck_reading_milli_total": icheck_sec_own_total,
            "icheck_by_status": count_by(icheck_own, "status"),
            "icheck_codes": sorted(str(r["code"]) for r in icheck_own),
            "icheck_reference_milli_mean": icheck_mean, "icheck_live": icheck_live_n,
        }  # fmt: skip
    icheck_tot0 = total_of(icheck_period, "reference_milli")
    icheck_tot1 = total_of(icheck_period, "reading_milli")
    icheck_tot2 = total_of(icheck_period, "tolerance_milli")
    icheck_ranked = sorted(
        icheck_period, key=lambda r: (-int_field(r, "reference_milli"), str(r["code"]))
    )
    icheck_days = sorted(d for r in icheck_period if (d := icheck_day(r, "checked_on")))
    icheck_weekend = sum(1 for d in icheck_days if d.weekday() >= 5)
    icheck_lags = [
        int_field(r, "reading_milli") - int_field(r, "reference_milli") for r in icheck_period
    ]
    icheck_matrix = {
        f"{g}|{st}": n
        for g in sorted(icheck_groups)
        for st, n in sorted(count_by(icheck_groups[g], "status").items())
    }
    icheck_p_dist = distribution(int_field(r, "reference_milli") for r in icheck_period)
    icheck_sec_dist = distribution(int_field(r, "reading_milli") for r in icheck_period)
    icheck_top = top_of(
        {k: len(v) for k, v in icheck_groups.items()}, len(icheck_period), "icheck_rows"
    )
    icheck_zero = sorted(
        str(r["code"]) for r in icheck_period if not int_field(r, "reference_milli")
    )
    icheck_missing = sorted(str(r["code"]) for r in icheck_period if not r.get("checked_by"))
    icheck_with_n = sum(1 for r in icheck_period if r.get("checked_by"))
    icheck_with_bp = ratio_bp_or_none(icheck_with_n, len(icheck_period))
    icheck_per_bp = ratio_bp_or_none(icheck_tot1, icheck_tot0)
    icheck_lag_dist = distribution(icheck_lags)
    icheck_span = (icheck_days[-1] - icheck_days[0]).days if len(icheck_days) > 1 else None
    icheck_live_bp = ratio_bp_or_none(len(icheck_live), len(icheck_period))
    icheck_largest = str(icheck_ranked[0]["code"]) if icheck_ranked else None
    icheck_smallest = str(icheck_ranked[-1]["code"]) if icheck_ranked else None
    icheck_earliest = icheck_days[0].isoformat() if icheck_days else None
    icheck_latest = icheck_days[-1].isoformat() if icheck_days else None
    return {
        "icheck_period_count": len(icheck_period), "icheck_all_count": len(icheck_all),
        "icheck_by_status": count_by(icheck_period, "status"),
        "icheck_live_count": len(icheck_live), "icheck_closed_count": len(icheck_closed),
        "icheck_live_bp": icheck_live_bp, "icheck_reference_milli_total": icheck_tot0,
        "icheck_reading_milli_total": icheck_tot1, "icheck_tolerance_milli_total": icheck_tot2,
        "icheck_reference_milli_distribution": icheck_p_dist,
        "icheck_reading_milli_distribution": icheck_sec_dist,
        "icheck_lag_distribution": icheck_lag_dist, "icheck_weekend_count": icheck_weekend,
        "icheck_distinct_instrument": len(icheck_groups), "icheck_top_instrument": icheck_top,
        "icheck_largest": icheck_largest, "icheck_smallest": icheck_smallest,
        "icheck_zero_reference_milli": icheck_zero, "icheck_missing_checked_by": icheck_missing,
        "icheck_with_checked_by_bp": icheck_with_bp, "icheck_earliest": icheck_earliest,
        "icheck_latest": icheck_latest, "icheck_span_days": icheck_span,
        "icheck_reading_milli_per_reference_milli_bp": icheck_per_bp,
        "icheck_live_codes": sorted(str(r["code"]) for r in icheck_live),
        "icheck_closed_codes": sorted(str(r["code"]) for r in icheck_closed),
        "icheck_status_matrix": icheck_matrix, "by_instrument": icheck_cells,
    }  # fmt: skip
