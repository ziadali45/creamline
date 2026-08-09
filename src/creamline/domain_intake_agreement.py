"""Intake agreement: cohort agreement cells."""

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


def supplier_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # supplier dates


def dslot_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # delivery_slot dates


def pschedule_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # price_schedule dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def supplier_cells(
    supplier_all: list[Record], supplier_start: date, supplier_end: date
) -> dict[str, object]:
    supplier_period = list(supplier_all)  # no cohort date recorded
    supplier_live = [r for r in supplier_period if r["status"] in ("prospect", "active")]
    supplier_closed = [r for r in supplier_period if r["status"] in ("suspended", "archived")]
    supplier_groups = grouped_by(supplier_period, "region")
    supplier_cells: dict[str, dict[str, object]] = {}
    for supplier_name in sorted(supplier_groups):
        supplier_own = supplier_groups[supplier_name]
        supplier_share = ratio_bp_or_none(len(supplier_own), len(supplier_period))
        supplier_mean = (
            total_of(supplier_own, "herd_size") // len(supplier_own) if supplier_own else None
        )
        supplier_live_n = sum(1 for r in supplier_own if r["status"] in ("prospect", "active"))
        supplier_p_own_total = total_of(supplier_own, "herd_size")
        supplier_sec_own_total = total_of(supplier_own, "distance_km")
        supplier_cells[supplier_name] = {
            "supplier_count": len(supplier_own), "supplier_share_bp": supplier_share,
            "supplier_herd_size_total": supplier_p_own_total,
            "supplier_distance_km_total": supplier_sec_own_total,
            "supplier_by_status": count_by(supplier_own, "status"),
            "supplier_codes": sorted(str(r["code"]) for r in supplier_own),
            "supplier_herd_size_mean": supplier_mean, "supplier_live": supplier_live_n,
        }  # fmt: skip
    supplier_tot0 = total_of(supplier_period, "herd_size")
    supplier_tot1 = total_of(supplier_period, "distance_km")
    supplier_tot2 = total_of(supplier_period, "payment_terms_days")
    supplier_ranked = sorted(
        supplier_period, key=lambda r: (-int_field(r, "herd_size"), str(r["code"]))
    )
    supplier_days: list[date] = []
    supplier_weekend = 0
    supplier_lags = [
        int_field(r, "distance_km") - int_field(r, "herd_size") for r in supplier_period
    ]
    supplier_matrix = {
        f"{g}|{st}": n
        for g in sorted(supplier_groups)
        for st, n in sorted(count_by(supplier_groups[g], "status").items())
    }
    supplier_p_dist = distribution(int_field(r, "herd_size") for r in supplier_period)
    supplier_sec_dist = distribution(int_field(r, "distance_km") for r in supplier_period)
    supplier_top = top_of(
        {k: len(v) for k, v in supplier_groups.items()}, len(supplier_period), "supplier_rows"
    )
    supplier_zero = sorted(str(r["code"]) for r in supplier_period if not int_field(r, "herd_size"))
    supplier_missing = sorted(str(r["code"]) for r in supplier_period if not r.get("certification"))
    supplier_with_n = sum(1 for r in supplier_period if r.get("certification"))
    supplier_with_bp = ratio_bp_or_none(supplier_with_n, len(supplier_period))
    supplier_per_bp = ratio_bp_or_none(supplier_tot1, supplier_tot0)
    supplier_lag_dist = distribution(supplier_lags)
    supplier_span = (supplier_days[-1] - supplier_days[0]).days if len(supplier_days) > 1 else None
    supplier_live_bp = ratio_bp_or_none(len(supplier_live), len(supplier_period))
    supplier_largest = str(supplier_ranked[0]["code"]) if supplier_ranked else None
    supplier_smallest = str(supplier_ranked[-1]["code"]) if supplier_ranked else None
    supplier_earliest = supplier_days[0].isoformat() if supplier_days else None
    supplier_latest = supplier_days[-1].isoformat() if supplier_days else None
    return {
        "supplier_period_count": len(supplier_period), "supplier_all_count": len(supplier_all),
        "supplier_by_status": count_by(supplier_period, "status"),
        "supplier_live_count": len(supplier_live), "supplier_closed_count": len(supplier_closed),
        "supplier_live_bp": supplier_live_bp, "supplier_herd_size_total": supplier_tot0,
        "supplier_distance_km_total": supplier_tot1,
        "supplier_payment_terms_days_total": supplier_tot2,
        "supplier_herd_size_distribution": supplier_p_dist,
        "supplier_distance_km_distribution": supplier_sec_dist,
        "supplier_lag_distribution": supplier_lag_dist,
        "supplier_weekend_count": supplier_weekend,
        "supplier_distinct_region": len(supplier_groups), "supplier_top_region": supplier_top,
        "supplier_largest": supplier_largest, "supplier_smallest": supplier_smallest,
        "supplier_zero_herd_size": supplier_zero,
        "supplier_missing_certification": supplier_missing,
        "supplier_with_certification_bp": supplier_with_bp,
        "supplier_earliest": supplier_earliest, "supplier_latest": supplier_latest,
        "supplier_span_days": supplier_span,
        "supplier_distance_km_per_herd_size_bp": supplier_per_bp,
        "supplier_live_codes": sorted(str(r["code"]) for r in supplier_live),
        "supplier_closed_codes": sorted(str(r["code"]) for r in supplier_closed),
        "supplier_status_matrix": supplier_matrix, "by_region": supplier_cells,
    }  # fmt: skip


def dslot_cells(dslot_all: list[Record], dslot_start: date, dslot_end: date) -> dict[str, object]:
    dslot_period = list(dslot_all)  # no cohort date recorded
    dslot_live = [r for r in dslot_period if r["status"] in ("active",)]
    dslot_closed = [r for r in dslot_period if r["status"] in ("paused", "archived")]
    dslot_groups = grouped_by(dslot_period, "weekday")
    dslot_cells: dict[str, dict[str, object]] = {}
    for dslot_name in sorted(dslot_groups):
        dslot_own = dslot_groups[dslot_name]
        dslot_share = ratio_bp_or_none(len(dslot_own), len(dslot_period))
        dslot_mean = total_of(dslot_own, "capacity_ml") // len(dslot_own) if dslot_own else None
        dslot_live_n = sum(1 for r in dslot_own if r["status"] in ("active",))
        dslot_p_own_total = total_of(dslot_own, "capacity_ml")
        dslot_cells[dslot_name] = {
            "dslot_count": len(dslot_own), "dslot_share_bp": dslot_share,
            "dslot_capacity_ml_total": dslot_p_own_total, "dslot_own_count": len(dslot_own),
            "dslot_by_status": count_by(dslot_own, "status"),
            "dslot_codes": sorted(str(r["code"]) for r in dslot_own),
            "dslot_capacity_ml_mean": dslot_mean, "dslot_live": dslot_live_n,
        }  # fmt: skip
    dslot_tot0 = total_of(dslot_period, "capacity_ml")
    dslot_ranked = sorted(
        dslot_period, key=lambda r: (-int_field(r, "capacity_ml"), str(r["code"]))
    )
    dslot_days: list[date] = []
    dslot_weekend = 0
    dslot_lags = [int_field(r, "capacity_ml") - int_field(r, "capacity_ml") for r in dslot_period]
    dslot_matrix = {
        f"{g}|{st}": n
        for g in sorted(dslot_groups)
        for st, n in sorted(count_by(dslot_groups[g], "status").items())
    }
    dslot_p_dist = distribution(int_field(r, "capacity_ml") for r in dslot_period)
    dslot_top = top_of(
        {k: len(v) for k, v in dslot_groups.items()}, len(dslot_period), "dslot_rows"
    )
    dslot_zero = sorted(str(r["code"]) for r in dslot_period if not int_field(r, "capacity_ml"))
    dslot_lag_dist = distribution(dslot_lags)
    dslot_span = (dslot_days[-1] - dslot_days[0]).days if len(dslot_days) > 1 else None
    dslot_live_bp = ratio_bp_or_none(len(dslot_live), len(dslot_period))
    dslot_largest = str(dslot_ranked[0]["code"]) if dslot_ranked else None
    dslot_smallest = str(dslot_ranked[-1]["code"]) if dslot_ranked else None
    dslot_earliest = dslot_days[0].isoformat() if dslot_days else None
    dslot_latest = dslot_days[-1].isoformat() if dslot_days else None
    return {
        "dslot_period_count": len(dslot_period), "dslot_all_count": len(dslot_all),
        "dslot_by_status": count_by(dslot_period, "status"), "dslot_live_count": len(dslot_live),
        "dslot_closed_count": len(dslot_closed), "dslot_live_bp": dslot_live_bp,
        "dslot_capacity_ml_total": dslot_tot0, "dslot_capacity_ml_distribution": dslot_p_dist,
        "dslot_lag_distribution": dslot_lag_dist, "dslot_weekend_count": dslot_weekend,
        "dslot_distinct_weekday": len(dslot_groups), "dslot_top_weekday": dslot_top,
        "dslot_largest": dslot_largest, "dslot_smallest": dslot_smallest,
        "dslot_zero_capacity_ml": dslot_zero, "dslot_earliest": dslot_earliest,
        "dslot_latest": dslot_latest, "dslot_span_days": dslot_span,
        "dslot_live_codes": sorted(str(r["code"]) for r in dslot_live),
        "dslot_closed_codes": sorted(str(r["code"]) for r in dslot_closed),
        "dslot_status_matrix": dslot_matrix, "by_weekday": dslot_cells,
    }  # fmt: skip


def pschedule_cells(
    pschedule_all: list[Record], pschedule_start: date, pschedule_end: date
) -> dict[str, object]:
    pschedule_period = [
        r
        for r in pschedule_all
        if _in(pschedule_day(r, "effective_from"), pschedule_start, pschedule_end)
    ]
    pschedule_live = [r for r in pschedule_period if r["status"] in ("draft", "approved")]
    pschedule_closed = [r for r in pschedule_period if r["status"] in ("void", "superseded")]
    pschedule_groups = grouped_by(pschedule_period, "supplier")
    pschedule_cells: dict[str, dict[str, object]] = {}
    for pschedule_name in sorted(pschedule_groups):
        pschedule_own = pschedule_groups[pschedule_name]
        pschedule_share = ratio_bp_or_none(len(pschedule_own), len(pschedule_period))
        pschedule_mean = (
            total_of(pschedule_own, "base_price_cents_per_litre") // len(pschedule_own)
            if pschedule_own
            else None
        )
        pschedule_live_n = sum(1 for r in pschedule_own if r["status"] in ("draft", "approved"))
        pschedule_p_own_total = total_of(pschedule_own, "base_price_cents_per_litre")
        pschedule_sec_own_total = total_of(pschedule_own, "fat_premium_bp")
        pschedule_cells[pschedule_name] = {
            "pschedule_count": len(pschedule_own), "pschedule_share_bp": pschedule_share,
            "pschedule_base_price_cents_per_litre_total": pschedule_p_own_total,
            "pschedule_fat_premium_bp_total": pschedule_sec_own_total,
            "pschedule_by_status": count_by(pschedule_own, "status"),
            "pschedule_codes": sorted(str(r["code"]) for r in pschedule_own),
            "pschedule_base_price_cents_per_litre_mean": pschedule_mean,
            "pschedule_live": pschedule_live_n,
        }  # fmt: skip
    pschedule_tot0 = total_of(pschedule_period, "base_price_cents_per_litre")
    pschedule_tot1 = total_of(pschedule_period, "fat_premium_bp")
    pschedule_tot2 = total_of(pschedule_period, "protein_premium_bp")
    pschedule_ranked = sorted(
        pschedule_period,
        key=lambda r: (-int_field(r, "base_price_cents_per_litre"), str(r["code"])),
    )
    pschedule_days = sorted(
        d for r in pschedule_period if (d := pschedule_day(r, "effective_from"))
    )
    pschedule_weekend = sum(1 for d in pschedule_days if d.weekday() >= 5)
    pschedule_lags = [
        (a - b).days
        for r in pschedule_period
        if (a := pschedule_day(r, "effective_to")) and (b := pschedule_day(r, "effective_from"))
    ]
    pschedule_matrix = {
        f"{g}|{st}": n
        for g in sorted(pschedule_groups)
        for st, n in sorted(count_by(pschedule_groups[g], "status").items())
    }
    pschedule_p_dist = distribution(
        int_field(r, "base_price_cents_per_litre") for r in pschedule_period
    )
    pschedule_sec_dist = distribution(int_field(r, "fat_premium_bp") for r in pschedule_period)
    pschedule_top = top_of(
        {k: len(v) for k, v in pschedule_groups.items()}, len(pschedule_period), "pschedule_rows"
    )
    pschedule_zero = sorted(
        str(r["code"]) for r in pschedule_period if not int_field(r, "base_price_cents_per_litre")
    )
    pschedule_per_bp = ratio_bp_or_none(pschedule_tot1, pschedule_tot0)
    pschedule_lag_dist = distribution(pschedule_lags)
    pschedule_span = (
        (pschedule_days[-1] - pschedule_days[0]).days if len(pschedule_days) > 1 else None
    )
    pschedule_live_bp = ratio_bp_or_none(len(pschedule_live), len(pschedule_period))
    pschedule_largest = str(pschedule_ranked[0]["code"]) if pschedule_ranked else None
    pschedule_smallest = str(pschedule_ranked[-1]["code"]) if pschedule_ranked else None
    pschedule_earliest = pschedule_days[0].isoformat() if pschedule_days else None
    pschedule_latest = pschedule_days[-1].isoformat() if pschedule_days else None
    return {
        "pschedule_period_count": len(pschedule_period),
        "pschedule_all_count": len(pschedule_all),
        "pschedule_by_status": count_by(pschedule_period, "status"),
        "pschedule_live_count": len(pschedule_live),
        "pschedule_closed_count": len(pschedule_closed), "pschedule_live_bp": pschedule_live_bp,
        "pschedule_base_price_cents_per_litre_total": pschedule_tot0,
        "pschedule_fat_premium_bp_total": pschedule_tot1,
        "pschedule_protein_premium_bp_total": pschedule_tot2,
        "pschedule_base_price_cents_per_litre_distribution": pschedule_p_dist,
        "pschedule_fat_premium_bp_distribution": pschedule_sec_dist,
        "pschedule_lag_distribution": pschedule_lag_dist,
        "pschedule_weekend_count": pschedule_weekend,
        "pschedule_distinct_supplier": len(pschedule_groups),
        "pschedule_top_supplier": pschedule_top, "pschedule_largest": pschedule_largest,
        "pschedule_smallest": pschedule_smallest,
        "pschedule_zero_base_price_cents_per_litre": pschedule_zero,
        "pschedule_earliest": pschedule_earliest, "pschedule_latest": pschedule_latest,
        "pschedule_span_days": pschedule_span,
        "pschedule_fat_premium_bp_per_base_price_cents_per_litre_bp": pschedule_per_bp,
        "pschedule_live_codes": sorted(str(r["code"]) for r in pschedule_live),
        "pschedule_closed_codes": sorted(str(r["code"]) for r in pschedule_closed),
        "pschedule_status_matrix": pschedule_matrix, "by_supplier": pschedule_cells,
    }  # fmt: skip
