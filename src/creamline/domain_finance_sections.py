"""Finance sections: cohort agreement cells."""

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


def cnote_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # credit_note dates


def pplan_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # payment_plan dates


def pinstalment_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # plan_instalment dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def cnote_cells(cnote_all: list[Record], cnote_start: date, cnote_end: date) -> dict[str, object]:
    cnote_period = [r for r in cnote_all if _in(cnote_day(r, "issued_on"), cnote_start, cnote_end)]
    cnote_live = [r for r in cnote_period if r["status"] in ("draft", "issued")]
    cnote_closed = [r for r in cnote_period if r["status"] in ("void",)]
    cnote_groups = grouped_by(cnote_period, "reason")
    cnote_cells: dict[str, dict[str, object]] = {}
    for cnote_name in sorted(cnote_groups):
        cnote_own = cnote_groups[cnote_name]
        cnote_share = ratio_bp_or_none(len(cnote_own), len(cnote_period))
        cnote_mean = total_of(cnote_own, "amount_cents") // len(cnote_own) if cnote_own else None
        cnote_live_n = sum(1 for r in cnote_own if r["status"] in ("draft", "issued"))
        cnote_p_own_total = total_of(cnote_own, "amount_cents")
        cnote_cells[cnote_name] = {
            "cnote_count": len(cnote_own), "cnote_share_bp": cnote_share,
            "cnote_amount_cents_total": cnote_p_own_total, "cnote_own_count": len(cnote_own),
            "cnote_by_status": count_by(cnote_own, "status"),
            "cnote_codes": sorted(str(r["code"]) for r in cnote_own),
            "cnote_amount_cents_mean": cnote_mean, "cnote_live": cnote_live_n,
        }  # fmt: skip
    cnote_tot0 = total_of(cnote_period, "amount_cents")
    cnote_ranked = sorted(
        cnote_period, key=lambda r: (-int_field(r, "amount_cents"), str(r["code"]))
    )
    cnote_days = sorted(d for r in cnote_period if (d := cnote_day(r, "issued_on")))
    cnote_weekend = sum(1 for d in cnote_days if d.weekday() >= 5)
    cnote_lags = [int_field(r, "amount_cents") - int_field(r, "amount_cents") for r in cnote_period]
    cnote_matrix = {
        f"{g}|{st}": n
        for g in sorted(cnote_groups)
        for st, n in sorted(count_by(cnote_groups[g], "status").items())
    }
    cnote_p_dist = distribution(int_field(r, "amount_cents") for r in cnote_period)
    cnote_top = top_of(
        {k: len(v) for k, v in cnote_groups.items()}, len(cnote_period), "cnote_rows"
    )
    cnote_zero = sorted(str(r["code"]) for r in cnote_period if not int_field(r, "amount_cents"))
    cnote_lag_dist = distribution(cnote_lags)
    cnote_span = (cnote_days[-1] - cnote_days[0]).days if len(cnote_days) > 1 else None
    cnote_live_bp = ratio_bp_or_none(len(cnote_live), len(cnote_period))
    cnote_largest = str(cnote_ranked[0]["code"]) if cnote_ranked else None
    cnote_smallest = str(cnote_ranked[-1]["code"]) if cnote_ranked else None
    cnote_earliest = cnote_days[0].isoformat() if cnote_days else None
    cnote_latest = cnote_days[-1].isoformat() if cnote_days else None
    return {
        "cnote_period_count": len(cnote_period), "cnote_all_count": len(cnote_all),
        "cnote_by_status": count_by(cnote_period, "status"), "cnote_live_count": len(cnote_live),
        "cnote_closed_count": len(cnote_closed), "cnote_live_bp": cnote_live_bp,
        "cnote_amount_cents_total": cnote_tot0, "cnote_amount_cents_distribution": cnote_p_dist,
        "cnote_lag_distribution": cnote_lag_dist, "cnote_weekend_count": cnote_weekend,
        "cnote_distinct_reason": len(cnote_groups), "cnote_top_reason": cnote_top,
        "cnote_largest": cnote_largest, "cnote_smallest": cnote_smallest,
        "cnote_zero_amount_cents": cnote_zero, "cnote_earliest": cnote_earliest,
        "cnote_latest": cnote_latest, "cnote_span_days": cnote_span,
        "cnote_live_codes": sorted(str(r["code"]) for r in cnote_live),
        "cnote_closed_codes": sorted(str(r["code"]) for r in cnote_closed),
        "cnote_status_matrix": cnote_matrix, "by_reason": cnote_cells,
    }  # fmt: skip


def pplan_cells(pplan_all: list[Record], pplan_start: date, pplan_end: date) -> dict[str, object]:
    pplan_period = [
        r for r in pplan_all if _in(pplan_day(r, "first_due_on"), pplan_start, pplan_end)
    ]
    pplan_live = [r for r in pplan_period if r["status"] in ("active",)]
    pplan_closed = [
        r for r in pplan_period if r["status"] in ("completed", "defaulted", "cancelled")
    ]
    pplan_groups = grouped_by(pplan_period, "invoice")
    pplan_cells: dict[str, dict[str, object]] = {}
    for pplan_name in sorted(pplan_groups):
        pplan_own = pplan_groups[pplan_name]
        pplan_share = ratio_bp_or_none(len(pplan_own), len(pplan_period))
        pplan_mean = total_of(pplan_own, "total_cents") // len(pplan_own) if pplan_own else None
        pplan_live_n = sum(1 for r in pplan_own if r["status"] in ("active",))
        pplan_p_own_total = total_of(pplan_own, "total_cents")
        pplan_sec_own_total = total_of(pplan_own, "instalments")
        pplan_cells[pplan_name] = {
            "pplan_count": len(pplan_own), "pplan_share_bp": pplan_share,
            "pplan_total_cents_total": pplan_p_own_total,
            "pplan_instalments_total": pplan_sec_own_total,
            "pplan_by_status": count_by(pplan_own, "status"),
            "pplan_codes": sorted(str(r["code"]) for r in pplan_own),
            "pplan_total_cents_mean": pplan_mean, "pplan_live": pplan_live_n,
        }  # fmt: skip
    pplan_tot0 = total_of(pplan_period, "total_cents")
    pplan_tot1 = total_of(pplan_period, "instalments")
    pplan_tot2 = total_of(pplan_period, "interval_days")
    pplan_ranked = sorted(
        pplan_period, key=lambda r: (-int_field(r, "total_cents"), str(r["code"]))
    )
    pplan_days = sorted(d for r in pplan_period if (d := pplan_day(r, "first_due_on")))
    pplan_weekend = sum(1 for d in pplan_days if d.weekday() >= 5)
    pplan_lags = [int_field(r, "instalments") - int_field(r, "total_cents") for r in pplan_period]
    pplan_matrix = {
        f"{g}|{st}": n
        for g in sorted(pplan_groups)
        for st, n in sorted(count_by(pplan_groups[g], "status").items())
    }
    pplan_p_dist = distribution(int_field(r, "total_cents") for r in pplan_period)
    pplan_sec_dist = distribution(int_field(r, "instalments") for r in pplan_period)
    pplan_top = top_of(
        {k: len(v) for k, v in pplan_groups.items()}, len(pplan_period), "pplan_rows"
    )
    pplan_zero = sorted(str(r["code"]) for r in pplan_period if not int_field(r, "total_cents"))
    pplan_per_bp = ratio_bp_or_none(pplan_tot1, pplan_tot0)
    pplan_lag_dist = distribution(pplan_lags)
    pplan_span = (pplan_days[-1] - pplan_days[0]).days if len(pplan_days) > 1 else None
    pplan_live_bp = ratio_bp_or_none(len(pplan_live), len(pplan_period))
    pplan_largest = str(pplan_ranked[0]["code"]) if pplan_ranked else None
    pplan_smallest = str(pplan_ranked[-1]["code"]) if pplan_ranked else None
    pplan_earliest = pplan_days[0].isoformat() if pplan_days else None
    pplan_latest = pplan_days[-1].isoformat() if pplan_days else None
    return {
        "pplan_period_count": len(pplan_period), "pplan_all_count": len(pplan_all),
        "pplan_by_status": count_by(pplan_period, "status"), "pplan_live_count": len(pplan_live),
        "pplan_closed_count": len(pplan_closed), "pplan_live_bp": pplan_live_bp,
        "pplan_total_cents_total": pplan_tot0, "pplan_instalments_total": pplan_tot1,
        "pplan_interval_days_total": pplan_tot2, "pplan_total_cents_distribution": pplan_p_dist,
        "pplan_instalments_distribution": pplan_sec_dist,
        "pplan_lag_distribution": pplan_lag_dist, "pplan_weekend_count": pplan_weekend,
        "pplan_distinct_invoice": len(pplan_groups), "pplan_top_invoice": pplan_top,
        "pplan_largest": pplan_largest, "pplan_smallest": pplan_smallest,
        "pplan_zero_total_cents": pplan_zero, "pplan_earliest": pplan_earliest,
        "pplan_latest": pplan_latest, "pplan_span_days": pplan_span,
        "pplan_instalments_per_total_cents_bp": pplan_per_bp,
        "pplan_live_codes": sorted(str(r["code"]) for r in pplan_live),
        "pplan_closed_codes": sorted(str(r["code"]) for r in pplan_closed),
        "pplan_status_matrix": pplan_matrix, "by_invoice": pplan_cells,
    }  # fmt: skip


def pinstalment_cells(
    pinstalment_all: list[Record], pinstalment_start: date, pinstalment_end: date
) -> dict[str, object]:
    pinstalment_period = [
        r
        for r in pinstalment_all
        if _in(pinstalment_day(r, "due_on"), pinstalment_start, pinstalment_end)
    ]
    pinstalment_live = [r for r in pinstalment_period if r["status"] in ("due", "missed")]
    pinstalment_closed = [r for r in pinstalment_period if r["status"] in ("paid", "waived")]
    pinstalment_groups = grouped_by(pinstalment_period, "plan")
    pinstalment_cells: dict[str, dict[str, object]] = {}
    for pinstalment_name in sorted(pinstalment_groups):
        pinstalment_own = pinstalment_groups[pinstalment_name]
        pinstalment_share = ratio_bp_or_none(len(pinstalment_own), len(pinstalment_period))
        pinstalment_mean = (
            total_of(pinstalment_own, "sequence") // len(pinstalment_own)
            if pinstalment_own
            else None
        )
        pinstalment_live_n = sum(1 for r in pinstalment_own if r["status"] in ("due", "missed"))
        pinstalment_p_own_total = total_of(pinstalment_own, "sequence")
        pinstalment_sec_own_total = total_of(pinstalment_own, "amount_cents")
        pinstalment_cells[pinstalment_name] = {
            "pinstalment_count": len(pinstalment_own), "pinstalment_share_bp": pinstalment_share,
            "pinstalment_sequence_total": pinstalment_p_own_total,
            "pinstalment_amount_cents_total": pinstalment_sec_own_total,
            "pinstalment_by_status": count_by(pinstalment_own, "status"),
            "pinstalment_codes": sorted(str(r["code"]) for r in pinstalment_own),
            "pinstalment_sequence_mean": pinstalment_mean, "pinstalment_live": pinstalment_live_n,
        }  # fmt: skip
    pinstalment_tot0 = total_of(pinstalment_period, "sequence")
    pinstalment_tot1 = total_of(pinstalment_period, "amount_cents")
    pinstalment_tot2 = total_of(pinstalment_period, "paid_cents")
    pinstalment_ranked = sorted(
        pinstalment_period, key=lambda r: (-int_field(r, "sequence"), str(r["code"]))
    )
    pinstalment_days = sorted(d for r in pinstalment_period if (d := pinstalment_day(r, "due_on")))
    pinstalment_weekend = sum(1 for d in pinstalment_days if d.weekday() >= 5)
    pinstalment_lags = [
        int_field(r, "amount_cents") - int_field(r, "sequence") for r in pinstalment_period
    ]
    pinstalment_matrix = {
        f"{g}|{st}": n
        for g in sorted(pinstalment_groups)
        for st, n in sorted(count_by(pinstalment_groups[g], "status").items())
    }
    pinstalment_p_dist = distribution(int_field(r, "sequence") for r in pinstalment_period)
    pinstalment_sec_dist = distribution(int_field(r, "amount_cents") for r in pinstalment_period)
    pinstalment_top = top_of(
        {k: len(v) for k, v in pinstalment_groups.items()},
        len(pinstalment_period),
        "pinstalment_rows",
    )
    pinstalment_zero = sorted(
        str(r["code"]) for r in pinstalment_period if not int_field(r, "sequence")
    )
    pinstalment_per_bp = ratio_bp_or_none(pinstalment_tot1, pinstalment_tot0)
    pinstalment_lag_dist = distribution(pinstalment_lags)
    pinstalment_span = (
        (pinstalment_days[-1] - pinstalment_days[0]).days if len(pinstalment_days) > 1 else None
    )
    pinstalment_live_bp = ratio_bp_or_none(len(pinstalment_live), len(pinstalment_period))
    pinstalment_largest = str(pinstalment_ranked[0]["code"]) if pinstalment_ranked else None
    pinstalment_smallest = str(pinstalment_ranked[-1]["code"]) if pinstalment_ranked else None
    pinstalment_earliest = pinstalment_days[0].isoformat() if pinstalment_days else None
    pinstalment_latest = pinstalment_days[-1].isoformat() if pinstalment_days else None
    return {
        "pinstalment_period_count": len(pinstalment_period),
        "pinstalment_all_count": len(pinstalment_all),
        "pinstalment_by_status": count_by(pinstalment_period, "status"),
        "pinstalment_live_count": len(pinstalment_live),
        "pinstalment_closed_count": len(pinstalment_closed),
        "pinstalment_live_bp": pinstalment_live_bp,
        "pinstalment_sequence_total": pinstalment_tot0,
        "pinstalment_amount_cents_total": pinstalment_tot1,
        "pinstalment_paid_cents_total": pinstalment_tot2,
        "pinstalment_sequence_distribution": pinstalment_p_dist,
        "pinstalment_amount_cents_distribution": pinstalment_sec_dist,
        "pinstalment_lag_distribution": pinstalment_lag_dist,
        "pinstalment_weekend_count": pinstalment_weekend,
        "pinstalment_distinct_plan": len(pinstalment_groups),
        "pinstalment_top_plan": pinstalment_top, "pinstalment_largest": pinstalment_largest,
        "pinstalment_smallest": pinstalment_smallest,
        "pinstalment_zero_sequence": pinstalment_zero,
        "pinstalment_earliest": pinstalment_earliest, "pinstalment_latest": pinstalment_latest,
        "pinstalment_span_days": pinstalment_span,
        "pinstalment_amount_cents_per_sequence_bp": pinstalment_per_bp,
        "pinstalment_live_codes": sorted(str(r["code"]) for r in pinstalment_live),
        "pinstalment_closed_codes": sorted(str(r["code"]) for r in pinstalment_closed),
        "pinstalment_status_matrix": pinstalment_matrix, "by_plan": pinstalment_cells,
    }  # fmt: skip
