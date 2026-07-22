"""Sales agreement: cohort agreement cells."""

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


def payment_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # payment dates


def expense_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # expense dates


def sorder_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # standing_order dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def payment_cells(
    payment_all: list[Record], payment_start: date, payment_end: date
) -> dict[str, object]:
    payment_period = [
        r for r in payment_all if _in(payment_day(r, "paid_on"), payment_start, payment_end)
    ]
    payment_live = [r for r in payment_period if r["status"] in ("recorded",)]
    payment_closed = [r for r in payment_period if r["status"] in ("void",)]
    payment_groups = grouped_by(payment_period, "method")
    payment_cells: dict[str, dict[str, object]] = {}
    for payment_name in sorted(payment_groups):
        payment_own = payment_groups[payment_name]
        payment_share = ratio_bp_or_none(len(payment_own), len(payment_period))
        payment_mean = (
            total_of(payment_own, "amount_cents") // len(payment_own) if payment_own else None
        )
        payment_live_n = sum(1 for r in payment_own if r["status"] in ("recorded",))
        payment_cells[payment_name] = {
            "payment_count": len(payment_own), "payment_share_bp": payment_share,
            "payment_amount_cents_total": total_of(payment_own, "amount_cents"),
            "payment_own_count": len(payment_own),
            "payment_by_status": count_by(payment_own, "status"),
            "payment_codes": sorted(str(r["code"]) for r in payment_own),
            "payment_amount_cents_mean": payment_mean, "payment_live": payment_live_n,
        }  # fmt: skip
    payment_amount_cents_total = total_of(payment_period, "amount_cents")
    payment_ranked = sorted(
        payment_period, key=lambda r: (-int_field(r, "amount_cents"), str(r["code"]))
    )
    payment_days = sorted(d for r in payment_period if (d := payment_day(r, "paid_on")))
    payment_weekend = sum(1 for d in payment_days if d.weekday() >= 5)
    payment_lags = [
        int_field(r, "amount_cents") - int_field(r, "amount_cents") for r in payment_period
    ]
    payment_matrix = {
        f"{g}|{st}": n
        for g in sorted(payment_groups)
        for st, n in sorted(count_by(payment_groups[g], "status").items())
    }
    payment_p_dist = distribution(int_field(r, "amount_cents") for r in payment_period)
    payment_top = top_of(
        {k: len(v) for k, v in payment_groups.items()}, len(payment_period), "payment_rows"
    )
    payment_zero = sorted(
        str(r["code"]) for r in payment_period if not int_field(r, "amount_cents")
    )
    payment_lag_dist = distribution(payment_lags)
    payment_span = (payment_days[-1] - payment_days[0]).days if len(payment_days) > 1 else None
    payment_live_bp = ratio_bp_or_none(len(payment_live), len(payment_period))
    payment_largest = str(payment_ranked[0]["code"]) if payment_ranked else None
    payment_smallest = str(payment_ranked[-1]["code"]) if payment_ranked else None
    payment_earliest = payment_days[0].isoformat() if payment_days else None
    payment_latest = payment_days[-1].isoformat() if payment_days else None
    return {
        "payment_period_count": len(payment_period), "payment_all_count": len(payment_all),
        "payment_by_status": count_by(payment_period, "status"),
        "payment_live_count": len(payment_live), "payment_closed_count": len(payment_closed),
        "payment_live_bp": payment_live_bp,
        "payment_amount_cents_total": payment_amount_cents_total,
        "payment_amount_cents_distribution": payment_p_dist,
        "payment_lag_distribution": payment_lag_dist, "payment_weekend_count": payment_weekend,
        "payment_distinct_method": len(payment_groups), "payment_top_method": payment_top,
        "payment_largest": payment_largest, "payment_smallest": payment_smallest,
        "payment_zero_amount_cents": payment_zero, "payment_earliest": payment_earliest,
        "payment_latest": payment_latest, "payment_span_days": payment_span,
        "payment_live_codes": sorted(str(r["code"]) for r in payment_live),
        "payment_closed_codes": sorted(str(r["code"]) for r in payment_closed),
        "payment_status_matrix": payment_matrix, "by_method": payment_cells,
    }  # fmt: skip


def expense_cells(
    expense_all: list[Record], expense_start: date, expense_end: date
) -> dict[str, object]:
    expense_period = [
        r for r in expense_all if _in(expense_day(r, "incurred_on"), expense_start, expense_end)
    ]
    expense_live = [r for r in expense_period if r["status"] in ("recorded",)]
    expense_closed = [r for r in expense_period if r["status"] in ("approved", "void")]
    expense_groups = grouped_by(expense_period, "category")
    expense_cells: dict[str, dict[str, object]] = {}
    for expense_name in sorted(expense_groups):
        expense_own = expense_groups[expense_name]
        expense_share = ratio_bp_or_none(len(expense_own), len(expense_period))
        expense_mean = (
            total_of(expense_own, "amount_cents") // len(expense_own) if expense_own else None
        )
        expense_live_n = sum(1 for r in expense_own if r["status"] in ("recorded",))
        expense_cells[expense_name] = {
            "expense_count": len(expense_own), "expense_share_bp": expense_share,
            "expense_amount_cents_total": total_of(expense_own, "amount_cents"),
            "expense_own_count": len(expense_own),
            "expense_by_status": count_by(expense_own, "status"),
            "expense_codes": sorted(str(r["code"]) for r in expense_own),
            "expense_amount_cents_mean": expense_mean, "expense_live": expense_live_n,
        }  # fmt: skip
    expense_amount_cents_total = total_of(expense_period, "amount_cents")
    expense_ranked = sorted(
        expense_period, key=lambda r: (-int_field(r, "amount_cents"), str(r["code"]))
    )
    expense_days = sorted(d for r in expense_period if (d := expense_day(r, "incurred_on")))
    expense_weekend = sum(1 for d in expense_days if d.weekday() >= 5)
    expense_lags = [
        int_field(r, "amount_cents") - int_field(r, "amount_cents") for r in expense_period
    ]
    expense_matrix = {
        f"{g}|{st}": n
        for g in sorted(expense_groups)
        for st, n in sorted(count_by(expense_groups[g], "status").items())
    }
    expense_p_dist = distribution(int_field(r, "amount_cents") for r in expense_period)
    expense_top = top_of(
        {k: len(v) for k, v in expense_groups.items()}, len(expense_period), "expense_rows"
    )
    expense_zero = sorted(
        str(r["code"]) for r in expense_period if not int_field(r, "amount_cents")
    )
    expense_missing = sorted(str(r["code"]) for r in expense_period if not r.get("supplier_name"))
    expense_with_n = sum(1 for r in expense_period if r.get("supplier_name"))
    expense_with_bp = ratio_bp_or_none(expense_with_n, len(expense_period))
    expense_lag_dist = distribution(expense_lags)
    expense_span = (expense_days[-1] - expense_days[0]).days if len(expense_days) > 1 else None
    expense_live_bp = ratio_bp_or_none(len(expense_live), len(expense_period))
    expense_largest = str(expense_ranked[0]["code"]) if expense_ranked else None
    expense_smallest = str(expense_ranked[-1]["code"]) if expense_ranked else None
    expense_earliest = expense_days[0].isoformat() if expense_days else None
    expense_latest = expense_days[-1].isoformat() if expense_days else None
    return {
        "expense_period_count": len(expense_period), "expense_all_count": len(expense_all),
        "expense_by_status": count_by(expense_period, "status"),
        "expense_live_count": len(expense_live), "expense_closed_count": len(expense_closed),
        "expense_live_bp": expense_live_bp,
        "expense_amount_cents_total": expense_amount_cents_total,
        "expense_amount_cents_distribution": expense_p_dist,
        "expense_lag_distribution": expense_lag_dist, "expense_weekend_count": expense_weekend,
        "expense_distinct_category": len(expense_groups), "expense_top_category": expense_top,
        "expense_largest": expense_largest, "expense_smallest": expense_smallest,
        "expense_zero_amount_cents": expense_zero,
        "expense_missing_supplier_name": expense_missing,
        "expense_with_supplier_name_bp": expense_with_bp, "expense_earliest": expense_earliest,
        "expense_latest": expense_latest, "expense_span_days": expense_span,
        "expense_live_codes": sorted(str(r["code"]) for r in expense_live),
        "expense_closed_codes": sorted(str(r["code"]) for r in expense_closed),
        "expense_status_matrix": expense_matrix, "by_category": expense_cells,
    }  # fmt: skip


def sorder_cells(
    sorder_all: list[Record], sorder_start: date, sorder_end: date
) -> dict[str, object]:
    sorder_period = [
        r for r in sorder_all if _in(sorder_day(r, "starts_on"), sorder_start, sorder_end)
    ]
    sorder_live = [r for r in sorder_period if r["status"] in ("active",)]
    sorder_closed = [r for r in sorder_period if r["status"] in ("paused", "cancelled")]
    sorder_groups = grouped_by(sorder_period, "weekday")
    sorder_cells: dict[str, dict[str, object]] = {}
    for sorder_name in sorted(sorder_groups):
        sorder_own = sorder_groups[sorder_name]
        sorder_share = ratio_bp_or_none(len(sorder_own), len(sorder_period))
        sorder_mean = total_of(sorder_own, "units") // len(sorder_own) if sorder_own else None
        sorder_live_n = sum(1 for r in sorder_own if r["status"] in ("active",))
        sorder_cells[sorder_name] = {
            "sorder_count": len(sorder_own), "sorder_share_bp": sorder_share,
            "sorder_units_total": total_of(sorder_own, "units"),
            "sorder_unit_price_cents_total": total_of(sorder_own, "unit_price_cents"),
            "sorder_by_status": count_by(sorder_own, "status"),
            "sorder_codes": sorted(str(r["code"]) for r in sorder_own),
            "sorder_units_mean": sorder_mean, "sorder_live": sorder_live_n,
        }  # fmt: skip
    sorder_units_total = total_of(sorder_period, "units")
    sorder_unit_price_cents_total = total_of(sorder_period, "unit_price_cents")
    sorder_ranked = sorted(sorder_period, key=lambda r: (-int_field(r, "units"), str(r["code"])))
    sorder_days = sorted(d for r in sorder_period if (d := sorder_day(r, "starts_on")))
    sorder_weekend = sum(1 for d in sorder_days if d.weekday() >= 5)
    sorder_lags = [
        (a - b).days
        for r in sorder_period
        if (a := sorder_day(r, "ends_on")) and (b := sorder_day(r, "starts_on"))
    ]
    sorder_matrix = {
        f"{g}|{st}": n
        for g in sorted(sorder_groups)
        for st, n in sorted(count_by(sorder_groups[g], "status").items())
    }
    sorder_p_dist = distribution(int_field(r, "units") for r in sorder_period)
    sorder_sec_dist = distribution(int_field(r, "unit_price_cents") for r in sorder_period)
    sorder_top = top_of(
        {k: len(v) for k, v in sorder_groups.items()}, len(sorder_period), "sorder_rows"
    )
    sorder_zero = sorted(str(r["code"]) for r in sorder_period if not int_field(r, "units"))
    sorder_missing = sorted(str(r["code"]) for r in sorder_period if not r.get("ends_on"))
    sorder_with_n = sum(1 for r in sorder_period if r.get("ends_on"))
    sorder_with_bp = ratio_bp_or_none(sorder_with_n, len(sorder_period))
    sorder_per_bp = ratio_bp_or_none(sorder_unit_price_cents_total, sorder_units_total)
    sorder_lag_dist = distribution(sorder_lags)
    sorder_span = (sorder_days[-1] - sorder_days[0]).days if len(sorder_days) > 1 else None
    sorder_live_bp = ratio_bp_or_none(len(sorder_live), len(sorder_period))
    sorder_largest = str(sorder_ranked[0]["code"]) if sorder_ranked else None
    sorder_smallest = str(sorder_ranked[-1]["code"]) if sorder_ranked else None
    sorder_earliest = sorder_days[0].isoformat() if sorder_days else None
    sorder_latest = sorder_days[-1].isoformat() if sorder_days else None
    return {
        "sorder_period_count": len(sorder_period), "sorder_all_count": len(sorder_all),
        "sorder_by_status": count_by(sorder_period, "status"),
        "sorder_live_count": len(sorder_live), "sorder_closed_count": len(sorder_closed),
        "sorder_live_bp": sorder_live_bp, "sorder_units_total": sorder_units_total,
        "sorder_unit_price_cents_total": sorder_unit_price_cents_total,
        "sorder_units_distribution": sorder_p_dist,
        "sorder_unit_price_cents_distribution": sorder_sec_dist,
        "sorder_lag_distribution": sorder_lag_dist, "sorder_weekend_count": sorder_weekend,
        "sorder_distinct_weekday": len(sorder_groups), "sorder_top_weekday": sorder_top,
        "sorder_largest": sorder_largest, "sorder_smallest": sorder_smallest,
        "sorder_zero_units": sorder_zero, "sorder_missing_ends_on": sorder_missing,
        "sorder_with_ends_on_bp": sorder_with_bp, "sorder_earliest": sorder_earliest,
        "sorder_latest": sorder_latest, "sorder_span_days": sorder_span,
        "sorder_unit_price_cents_per_units_bp": sorder_per_bp,
        "sorder_live_codes": sorted(str(r["code"]) for r in sorder_live),
        "sorder_closed_codes": sorted(str(r["code"]) for r in sorder_closed),
        "sorder_status_matrix": sorder_matrix, "by_weekday": sorder_cells,
    }  # fmt: skip
