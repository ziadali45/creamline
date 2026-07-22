"""Sales sections: cohort agreement cells."""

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


def oline_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # order_line dates


def invoice_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # invoice dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def oline_cells(oline_all: list[Record], oline_start: date, oline_end: date) -> dict[str, object]:
    oline_period = list(oline_all)  # no cohort date recorded
    oline_live = [r for r in oline_period if r["status"] in ("pending", "allocated")]
    oline_closed = [r for r in oline_period if r["status"] in ("shipped", "cancelled")]
    oline_groups = grouped_by(oline_period, "product_name")
    oline_cells: dict[str, dict[str, object]] = {}
    for oline_name in sorted(oline_groups):
        oline_own = oline_groups[oline_name]
        oline_share = ratio_bp_or_none(len(oline_own), len(oline_period))
        oline_mean = total_of(oline_own, "units") // len(oline_own) if oline_own else None
        oline_live_n = sum(1 for r in oline_own if r["status"] in ("pending", "allocated"))
        oline_cells[oline_name] = {
            "oline_count": len(oline_own), "oline_share_bp": oline_share,
            "oline_units_total": total_of(oline_own, "units"),
            "oline_unit_price_cents_total": total_of(oline_own, "unit_price_cents"),
            "oline_by_status": count_by(oline_own, "status"),
            "oline_codes": sorted(str(r["code"]) for r in oline_own),
            "oline_units_mean": oline_mean, "oline_live": oline_live_n,
        }  # fmt: skip
    oline_units_total = total_of(oline_period, "units")
    oline_unit_price_cents_total = total_of(oline_period, "unit_price_cents")
    oline_ranked = sorted(oline_period, key=lambda r: (-int_field(r, "units"), str(r["code"])))
    oline_days: list[date] = []
    oline_weekend = 0
    oline_lags = [int_field(r, "unit_price_cents") - int_field(r, "units") for r in oline_period]
    oline_matrix = {
        f"{g}|{st}": n
        for g in sorted(oline_groups)
        for st, n in sorted(count_by(oline_groups[g], "status").items())
    }
    oline_p_dist = distribution(int_field(r, "units") for r in oline_period)
    oline_sec_dist = distribution(int_field(r, "unit_price_cents") for r in oline_period)
    oline_top = top_of(
        {k: len(v) for k, v in oline_groups.items()}, len(oline_period), "oline_rows"
    )
    oline_zero = sorted(str(r["code"]) for r in oline_period if not int_field(r, "units"))
    oline_per_bp = ratio_bp_or_none(oline_unit_price_cents_total, oline_units_total)
    oline_lag_dist = distribution(oline_lags)
    oline_span = (oline_days[-1] - oline_days[0]).days if len(oline_days) > 1 else None
    oline_live_bp = ratio_bp_or_none(len(oline_live), len(oline_period))
    oline_largest = str(oline_ranked[0]["code"]) if oline_ranked else None
    oline_smallest = str(oline_ranked[-1]["code"]) if oline_ranked else None
    oline_earliest = oline_days[0].isoformat() if oline_days else None
    oline_latest = oline_days[-1].isoformat() if oline_days else None
    return {
        "oline_period_count": len(oline_period), "oline_all_count": len(oline_all),
        "oline_by_status": count_by(oline_period, "status"), "oline_live_count": len(oline_live),
        "oline_closed_count": len(oline_closed), "oline_live_bp": oline_live_bp,
        "oline_units_total": oline_units_total,
        "oline_unit_price_cents_total": oline_unit_price_cents_total,
        "oline_units_distribution": oline_p_dist,
        "oline_unit_price_cents_distribution": oline_sec_dist,
        "oline_lag_distribution": oline_lag_dist, "oline_weekend_count": oline_weekend,
        "oline_distinct_product_name": len(oline_groups), "oline_top_product_name": oline_top,
        "oline_largest": oline_largest, "oline_smallest": oline_smallest,
        "oline_zero_units": oline_zero, "oline_earliest": oline_earliest,
        "oline_latest": oline_latest, "oline_span_days": oline_span,
        "oline_unit_price_cents_per_units_bp": oline_per_bp,
        "oline_live_codes": sorted(str(r["code"]) for r in oline_live),
        "oline_closed_codes": sorted(str(r["code"]) for r in oline_closed),
        "oline_status_matrix": oline_matrix, "by_product_name": oline_cells,
    }  # fmt: skip


def invoice_cells(
    invoice_all: list[Record], invoice_start: date, invoice_end: date
) -> dict[str, object]:
    invoice_period = [
        r for r in invoice_all if _in(invoice_day(r, "issued_on"), invoice_start, invoice_end)
    ]
    invoice_live = [r for r in invoice_period if r["status"] in ("issued", "part_paid", "overdue")]
    invoice_closed = [r for r in invoice_period if r["status"] in ("paid", "void")]
    invoice_groups = grouped_by(invoice_period, "customer")
    invoice_cells: dict[str, dict[str, object]] = {}
    for invoice_name in sorted(invoice_groups):
        invoice_own = invoice_groups[invoice_name]
        invoice_share = ratio_bp_or_none(len(invoice_own), len(invoice_period))
        invoice_mean = (
            total_of(invoice_own, "amount_cents") // len(invoice_own) if invoice_own else None
        )
        invoice_live_n = sum(
            1 for r in invoice_own if r["status"] in ("issued", "part_paid", "overdue")
        )
        invoice_cells[invoice_name] = {
            "invoice_count": len(invoice_own), "invoice_share_bp": invoice_share,
            "invoice_amount_cents_total": total_of(invoice_own, "amount_cents"),
            "invoice_paid_cents_total": total_of(invoice_own, "paid_cents"),
            "invoice_by_status": count_by(invoice_own, "status"),
            "invoice_codes": sorted(str(r["code"]) for r in invoice_own),
            "invoice_amount_cents_mean": invoice_mean, "invoice_live": invoice_live_n,
        }  # fmt: skip
    invoice_amount_cents_total = total_of(invoice_period, "amount_cents")
    invoice_paid_cents_total = total_of(invoice_period, "paid_cents")
    invoice_ranked = sorted(
        invoice_period, key=lambda r: (-int_field(r, "amount_cents"), str(r["code"]))
    )
    invoice_days = sorted(d for r in invoice_period if (d := invoice_day(r, "issued_on")))
    invoice_weekend = sum(1 for d in invoice_days if d.weekday() >= 5)
    invoice_lags = [
        (a - b).days
        for r in invoice_period
        if (a := invoice_day(r, "due_on")) and (b := invoice_day(r, "issued_on"))
    ]
    invoice_matrix = {
        f"{g}|{st}": n
        for g in sorted(invoice_groups)
        for st, n in sorted(count_by(invoice_groups[g], "status").items())
    }
    invoice_p_dist = distribution(int_field(r, "amount_cents") for r in invoice_period)
    invoice_sec_dist = distribution(int_field(r, "paid_cents") for r in invoice_period)
    invoice_top = top_of(
        {k: len(v) for k, v in invoice_groups.items()}, len(invoice_period), "invoice_rows"
    )
    invoice_zero = sorted(
        str(r["code"]) for r in invoice_period if not int_field(r, "amount_cents")
    )
    invoice_per_bp = ratio_bp_or_none(invoice_paid_cents_total, invoice_amount_cents_total)
    invoice_lag_dist = distribution(invoice_lags)
    invoice_span = (invoice_days[-1] - invoice_days[0]).days if len(invoice_days) > 1 else None
    invoice_live_bp = ratio_bp_or_none(len(invoice_live), len(invoice_period))
    invoice_largest = str(invoice_ranked[0]["code"]) if invoice_ranked else None
    invoice_smallest = str(invoice_ranked[-1]["code"]) if invoice_ranked else None
    invoice_earliest = invoice_days[0].isoformat() if invoice_days else None
    invoice_latest = invoice_days[-1].isoformat() if invoice_days else None
    return {
        "invoice_period_count": len(invoice_period), "invoice_all_count": len(invoice_all),
        "invoice_by_status": count_by(invoice_period, "status"),
        "invoice_live_count": len(invoice_live), "invoice_closed_count": len(invoice_closed),
        "invoice_live_bp": invoice_live_bp,
        "invoice_amount_cents_total": invoice_amount_cents_total,
        "invoice_paid_cents_total": invoice_paid_cents_total,
        "invoice_amount_cents_distribution": invoice_p_dist,
        "invoice_paid_cents_distribution": invoice_sec_dist,
        "invoice_lag_distribution": invoice_lag_dist, "invoice_weekend_count": invoice_weekend,
        "invoice_distinct_customer": len(invoice_groups), "invoice_top_customer": invoice_top,
        "invoice_largest": invoice_largest, "invoice_smallest": invoice_smallest,
        "invoice_zero_amount_cents": invoice_zero, "invoice_earliest": invoice_earliest,
        "invoice_latest": invoice_latest, "invoice_span_days": invoice_span,
        "invoice_paid_cents_per_amount_cents_bp": invoice_per_bp,
        "invoice_live_codes": sorted(str(r["code"]) for r in invoice_live),
        "invoice_closed_codes": sorted(str(r["code"]) for r in invoice_closed),
        "invoice_status_matrix": invoice_matrix, "by_customer": invoice_cells,
    }  # fmt: skip
