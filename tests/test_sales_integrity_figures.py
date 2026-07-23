"""Sales integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_sales_integrity import _sales_scenario

from creamline.domain_sales_integrity import sales_integrity_report


def test_sales_integrity_figures(seeded: SeedStore) -> None:
    _sales_scenario(seeded)
    report = sales_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    order_line_section = section(report, "order_line")
    assert order_line_section["oline_all_count"] == 9
    assert order_line_section["oline_by_status"] == {"allocated": 3, "cancelled": 3, "pending": 3}
    # fmt: off
    assert order_line_section["oline_closed_codes"] == [
        'order-line-1', 'order-line-5', 'order-line-7',
    ]
    # fmt: on
    assert order_line_section["oline_closed_count"] == 3
    invoice_section = section(report, "invoice")
    assert invoice_section["invoice_all_count"] == 9
    # fmt: off
    assert invoice_section["invoice_amount_cents_distribution"] == {
        'count': 6, 'max': 28000, 'mean': 24666, 'median': 24000, 'min': 20000,
        'total': 148000,
    }
    # fmt: on
    assert invoice_section["invoice_amount_cents_total"] == 148000
    assert invoice_section["invoice_by_status"] == {"part_paid": 6}
    payment_section = section(report, "payment")
    assert payment_section["payment_all_count"] == 9
    # fmt: off
    assert payment_section["payment_amount_cents_distribution"] == {
        'count': 6, 'max': 3000, 'mean': 2166, 'median': 2000, 'min': 1000,
        'total': 13000,
    }
    # fmt: on
    assert payment_section["payment_amount_cents_total"] == 13000
    assert payment_section["payment_by_status"] == {"recorded": 1, "void": 5}
    expense_section = section(report, "expense")
    assert expense_section["expense_all_count"] == 9
    # fmt: off
    assert expense_section["expense_amount_cents_distribution"] == {
        'count': 6, 'max': 9000, 'mean': 7333, 'median': 7000, 'min': 5000,
        'total': 44000,
    }
    # fmt: on
    assert expense_section["expense_amount_cents_total"] == 44000
    assert expense_section["expense_by_status"] == {"approved": 2, "recorded": 1, "void": 3}
    standing_order_section = section(report, "standing_order")
    assert standing_order_section["sorder_all_count"] == 9
    assert standing_order_section["sorder_by_status"] == {"active": 1, "cancelled": 3, "paused": 2}
    # fmt: off
    assert standing_order_section["sorder_closed_codes"] == [
        'standing-order-1', 'standing-order-2', 'standing-order-4', 'standing-order-5',
        'standing-order-7',
    ]
    # fmt: on
    assert standing_order_section["sorder_closed_count"] == 5
    payment_agree = section(report, "payment_agreement")
    assert payment_agree["invoice_count"] == 9
    assert payment_agree["invoice_cover_bp"] == 10000
    # fmt: off
    assert payment_agree["invoice_with_payment"] == [
        'invoice-0', 'invoice-1', 'invoice-2', 'invoice-3', 'invoice-4', 'invoice-5',
        'invoice-6', 'invoice-7', 'invoice-8',
    ]
    # fmt: on
    assert payment_agree["invoice_without_payment"] == []
    # fmt: off
    assert payment_agree["payment_amount_cents_per_invoice"] == {
        'invoice-0': 1000, 'invoice-1': 2000, 'invoice-2': 3000, 'invoice-3': 1000,
        'invoice-4': 2000, 'invoice-5': 3000, 'invoice-6': 1000, 'invoice-7': 2000,
        'invoice-8': 3000,
    }
    # fmt: on
    assert payment_agree["payment_amount_cents_total"] == 18000
    assert payment_agree["payment_count"] == 9
    cycle_section = section(report, "cycle")
    assert cycle_section["expense_period_count"] == 6
    assert cycle_section["invoice_period_count"] == 6
    assert cycle_section["order_line_period_count"] == 9
    assert cycle_section["payment_period_count"] == 6
    assert cycle_section["standing_order_period_count"] == 6
    previous_section = section(report, "previous")
    assert previous_section["expense_amount_cents"] == 14000
    assert previous_section["expense_count"] == 2
    assert previous_section["invoice_amount_cents"] == 48000
    assert previous_section["invoice_count"] == 2
    assert previous_section["order_line_count"] == 9
    assert previous_section["order_line_count_delta"] == 0
    assert previous_section["order_line_units"] == 315
    assert previous_section["payment_amount_cents"] == 4000
    assert previous_section["payment_count"] == 2
    assert previous_section["period"] == "2026-05"
    assert previous_section["standing_order_count"] == 2
    assert previous_section["standing_order_units"] == 70
    gaps_section = section(report, "gaps")
    assert gaps_section["delivery_cost_cents"] is None
    assert gaps_section["sales_commission_cents"] is None
    assert gaps_section["return_units"] is None
    assert gaps_section["discount_cents"] is None
    basis_section = section(report, "basis")
    # fmt: off
    assert sorted(basis_section) == [
        'cohort', 'expense', 'gaps', 'invoice', 'order_line', 'payment',
        'payment_agreement', 'previous', 'standing_order',
    ]
    # fmt: on
