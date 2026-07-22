"""Sales integrity: order lines, invoices, payments, expenses, and standing orders agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_sales_agreement import expense_cells, payment_cells, sorder_cells
from creamline.domain_sales_sections import invoice_cells, oline_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_SALES_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "order_line": "period by whole register, grouped by product_name, sums "
    "of units, unit_price_cents",
    "invoice": "period by issued_on, grouped by customer, sums of amount_cents, paid_cents",
    "payment": "period by paid_on, grouped by method, sums of amount_cents",
    "expense": "period by incurred_on, grouped by category, sums of amount_cents",
    "standing_order": "period by starts_on, grouped by weekday, sums of units, unit_price_cents",
    "payment_agreement": "payment grouped by invoice against every invoice; "
    "childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "delivery_cost_cents, sales_commission_cents, "
    "return_units, discount_cents None; no record carries them",
}

_SALES_GAPS = {
    "delivery_cost_cents": None, "sales_commission_cents": None, "return_units": None,
    "discount_cents": None,
}  # fmt: skip


def _sales_headline(
    order_line: list[Record],
    invoice: list[Record],
    payment: list[Record],
    expense: list[Record],
    standing_order: list[Record],
    period: str,
) -> dict[str, int]:
    return {
        "order_line_count": len(order_line),
        "order_line_units": total_of(order_line, "units"),
        "invoice_count": len(in_period(invoice, "issued_on", period)),
        "invoice_amount_cents": sum(
            int_field(r, "amount_cents") for r in in_period(invoice, "issued_on", period)
        ),
        "payment_count": len(in_period(payment, "paid_on", period)),
        "payment_amount_cents": sum(
            int_field(r, "amount_cents") for r in in_period(payment, "paid_on", period)
        ),
        "expense_count": len(in_period(expense, "incurred_on", period)),
        "expense_amount_cents": sum(
            int_field(r, "amount_cents") for r in in_period(expense, "incurred_on", period)
        ),
        "standing_order_count": len(in_period(standing_order, "starts_on", period)),
        "standing_order_units": sum(
            int_field(r, "units") for r in in_period(standing_order, "starts_on", period)
        ),
    }


def _payment_agreement(invoice: list[Record], payment: list[Record]) -> dict[str, object]:
    payment_by_parent = grouped_by(payment, "invoice")
    invoice_codes = sorted(str(r["code"]) for r in invoice)
    payment_with = sorted(c for c in invoice_codes if c in payment_by_parent)
    payment_without = sorted(c for c in invoice_codes if c not in payment_by_parent)
    payment_cover = ratio_bp_or_none(len(payment_with), len(invoice_codes))
    payment_amt_by = {
        c: total_of(payment_by_parent.get(c, []), "amount_cents") for c in invoice_codes
    }
    payment_n_by = {c: len(payment_by_parent.get(c, [])) for c in invoice_codes}
    return {
        "invoice_count": len(invoice), "payment_count": len(payment),
        "invoice_with_payment": payment_with,
        "invoice_without_payment": payment_without,
        "invoice_cover_bp": payment_cover,
        "payment_amount_cents_total": total_of(payment, "amount_cents"),
        "payment_per_invoice": payment_n_by,
        "payment_amount_cents_per_invoice": payment_amt_by,
    }  # fmt: skip


def sales_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Sales integrity: order lines, invoices, payments, expenses, and standing orders agreed."""
    sales_start, sales_end = period_bounds(period)
    order_line = store.all_records("order_line")
    invoice = store.all_records("invoice")
    payment = store.all_records("payment")
    expense = store.all_records("expense")
    standing_order = store.all_records("standing_order")
    sales_headline_now = _sales_headline(
        order_line, invoice, payment, expense, standing_order, period
    )
    sales_previous = _sales_headline(
        order_line, invoice, payment, expense, standing_order, previous_period(period)
    )
    order_line_section = oline_cells(order_line, sales_start, sales_end)
    invoice_section = invoice_cells(invoice, sales_start, sales_end)
    payment_section = payment_cells(payment, sales_start, sales_end)
    expense_section = expense_cells(expense, sales_start, sales_end)
    standing_order_section = sorder_cells(standing_order, sales_start, sales_end)
    sales_sections: dict[str, object] = {
        "order_line": order_line_section,
        "invoice": invoice_section,
        "payment": payment_section,
        "expense": expense_section,
        "standing_order": standing_order_section,
        "payment_agreement": _payment_agreement(invoice, payment),
        "cycle": {
            "order_line_period_count": order_line_section["oline_period_count"],
            "invoice_period_count": invoice_section["invoice_period_count"],
            "payment_period_count": payment_section["payment_period_count"],
            "expense_period_count": expense_section["expense_period_count"],
            "standing_order_period_count": standing_order_section["sorder_period_count"],
        },
        "previous": previous_section(
            period,
            sales_previous,
            order_line_count_delta=sales_headline_now["order_line_count"]
            - sales_previous["order_line_count"],
        ),
    }
    return analytics_report(period, _SALES_BASIS, sales_sections, gaps=dict(_SALES_GAPS))
