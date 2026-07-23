"""Sales integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_sales_integrity import _sales_scenario

from creamline.domain_sales_integrity import sales_integrity_report


def test_sales_integrity_cells(seeded: SeedStore) -> None:
    _sales_scenario(seeded)
    report = sales_integrity_report(seeded, "2026-06")
    order_line_cells = section(report, "order_line")["by_product_name"]
    assert isinstance(order_line_cells, dict)
    # fmt: off
    assert order_line_cells["product name 0"] == {
        'oline_by_status': {'pending': 1}, 'oline_codes': ['order-line-0'],
        'oline_count': 1, 'oline_live': 1, 'oline_share_bp': 1111,
        'oline_unit_price_cents_total': 1500, 'oline_units_mean': 3,
        'oline_units_total': 3,
    }
    # fmt: on
    # fmt: off
    assert section(report, "order_line")["oline_status_matrix"] == {
        'product name 0|pending': 1, 'product name 1|cancelled': 1,
        'product name 2|allocated': 1, 'product name 3|pending': 1,
        'product name 4|allocated': 1, 'product name 5|cancelled': 1,
        'product name 6|pending': 1, 'product name 7|cancelled': 1,
        'product name 8|allocated': 1,
    }
    # fmt: on
    invoice_cells = section(report, "invoice")["by_customer"]
    assert isinstance(invoice_cells, dict)
    # fmt: off
    assert invoice_cells["customer-0"] == {
        'invoice_amount_cents_mean': 20000, 'invoice_amount_cents_total': 20000,
        'invoice_by_status': {'part_paid': 1}, 'invoice_codes': ['invoice-3'],
        'invoice_count': 1, 'invoice_live': 1, 'invoice_paid_cents_total': 4000,
        'invoice_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "invoice")["invoice_status_matrix"] == {
        'customer-0|part_paid': 1, 'customer-1|part_paid': 3, 'customer-2|part_paid': 2,
    }
    # fmt: on
    payment_cells = section(report, "payment")["by_method"]
    assert isinstance(payment_cells, dict)
    # fmt: off
    assert payment_cells["bank"] == {
        'payment_amount_cents_mean': 2333, 'payment_amount_cents_total': 7000,
        'payment_by_status': {'recorded': 1, 'void': 2}, 'payment_codes': ['payment-2',
        'payment-3', 'payment-5'], 'payment_count': 3, 'payment_live': 1,
        'payment_own_count': 3, 'payment_share_bp': 5000,
    }
    # fmt: on
    # fmt: off
    assert section(report, "payment")["payment_status_matrix"] == {
        'bank|recorded': 1, 'bank|void': 2, 'card|void': 3,
    }
    # fmt: on
    expense_cells = section(report, "expense")["by_category"]
    assert isinstance(expense_cells, dict)
    # fmt: off
    assert expense_cells["cultures"] == {
        'expense_amount_cents_mean': 7000, 'expense_amount_cents_total': 7000,
        'expense_by_status': {'void': 1}, 'expense_codes': ['expense-7'],
        'expense_count': 1, 'expense_live': 0, 'expense_own_count': 1,
        'expense_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "expense")["expense_status_matrix"] == {
        'cultures|void': 1, 'labour|approved': 1, 'maintenance|recorded': 1,
        'packaging|void': 1, 'transport|void': 1, 'utilities|approved': 1,
    }
    # fmt: on
    standing_order_cells = section(report, "standing_order")["by_weekday"]
    assert isinstance(standing_order_cells, dict)
    # fmt: off
    assert standing_order_cells["friday"] == {
        'sorder_by_status': {'paused': 1}, 'sorder_codes': ['standing-order-4'],
        'sorder_count': 1, 'sorder_live': 0, 'sorder_share_bp': 1667,
        'sorder_unit_price_cents_total': 1800, 'sorder_units_mean': 35,
        'sorder_units_total': 35,
    }
    # fmt: on
    # fmt: off
    assert section(report, "standing_order")["sorder_status_matrix"] == {
        'friday|paused': 1, 'monday|cancelled': 1, 'saturday|cancelled': 1,
        'thursday|active': 1, 'tuesday|cancelled': 1, 'wednesday|paused': 1,
    }
    # fmt: on


def test_sales_integrity_empty(seeded: SeedStore) -> None:
    report = sales_integrity_report(seeded, "2027-01")
    assert section(report, "invoice")["invoice_period_count"] == 0
    assert section(report, "invoice")["invoice_live_bp"] is None
    assert section(report, "payment")["payment_period_count"] == 0
    assert section(report, "payment")["payment_live_bp"] is None
    assert section(report, "expense")["expense_period_count"] == 0
    assert section(report, "expense")["expense_live_bp"] is None
    assert section(report, "standing_order")["sorder_period_count"] == 0
    assert section(report, "standing_order")["sorder_live_bp"] is None
    assert section(report, "gaps")["delivery_cost_cents"] is None
    assert section(report, "gaps")["sales_commission_cents"] is None
    assert section(report, "gaps")["return_units"] is None
    assert section(report, "gaps")["discount_cents"] is None


def test_sales_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("sales")
    report = group.json("sales-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["delivery_cost_cents"] is None
    text = group.ok("sales-integrity", "2026-06").out
    assert "delivery_cost_cents" in text
