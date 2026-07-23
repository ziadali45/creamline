"""Sales integrity: order lines, invoices, payments, expenses, and standing orders agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_sales_integrity import sales_integrity_report


def _sales_scenario(seeded: SeedStore) -> None:
    sales_customer_fields = ("name", "channel", "email", "credit_limit_cents")
    # fmt: off
    sales_customer_rows = (
        ('customer-0', 'name 0', 'wholesale', 'email 0', 9000000),
        ('customer-1', 'name 1', 'retail', 'email 1', 9000000),
        ('customer-2', 'name 2', None, None, None),
    )
    # fmt: on
    for customer_row in sales_customer_rows:
        customer_vals = {
            k: v
            for k, v in zip(sales_customer_fields, customer_row[1:], strict=True)
            if v is not None
        }
        seeded.make("customer", customer_row[0], **customer_vals)
    sales_sales_order_fields = ("customer", "ordered_on", "due_on", "notes")
    # fmt: off
    sales_sales_order_rows = (
        ('sales-order-0', 'customer-0', '2026-05-06', '2026-05-06', 'notes 0'),
        ('sales-order-1', 'customer-1', '2026-06-02', '2026-06-02', 'notes 1'),
        ('sales-order-2', 'customer-2', '2026-06-09', '2026-06-09', None),
    )
    # fmt: on
    for sorder_row in sales_sales_order_rows:
        sorder_vals = {
            k: v
            for k, v in zip(sales_sales_order_fields, sorder_row[1:], strict=True)
            if v is not None
        }
        seeded.make("sales_order", sorder_row[0], **sorder_vals)
    sales_order_line_fields = ("order", "product_name", "units", "unit_price_cents")
    # fmt: off
    sales_order_line_rows = (
        ('order-line-0', 'sales-order-0', 'product name 0', 3, 1500),
        ('order-line-1', 'sales-order-1', 'product name 1', 11, 1800),
        ('order-line-2', 'sales-order-2', 'product name 2', 19, 2100),
        ('order-line-3', 'sales-order-0', 'product name 3', 27, 1500),
        ('order-line-4', 'sales-order-1', 'product name 4', 35, 1800),
        ('order-line-5', 'sales-order-2', 'product name 5', 43, 2100),
        ('order-line-6', 'sales-order-0', 'product name 6', 51, 1500),
        ('order-line-7', 'sales-order-1', 'product name 7', 59, 1800),
        ('order-line-8', 'sales-order-2', 'product name 8', 67, 2100),
    )
    # fmt: on
    for oline_row in sales_order_line_rows:
        oline_vals = {
            k: v
            for k, v in zip(sales_order_line_fields, oline_row[1:], strict=True)
            if v is not None
        }
        seeded.make("order_line", oline_row[0], **oline_vals)
    sales_invoice_fields = (
        "customer",
        "order",
        "issued_on",
        "due_on",
        "amount_cents",
        "paid_cents",
    )
    # fmt: off
    sales_invoice_rows = (
        ('invoice-0', 'customer-0', 'sales-order-0', '2026-05-06', '2026-06-05', 20000, 0),
        ('invoice-1', 'customer-1', 'sales-order-1', '2026-06-02', '2026-07-02', 24000, 1000),
        ('invoice-2', 'customer-2', None, '2026-06-09', '2026-07-09', 28000, None),
        ('invoice-3', 'customer-0', 'sales-order-0', '2026-06-16', '2026-07-16', 20000, 3000),
        ('invoice-4', 'customer-1', 'sales-order-1', '2026-06-23', '2026-07-23', 24000, 0),
        ('invoice-5', 'customer-2', None, '2026-06-27', '2026-07-27', 28000, None),
        ('invoice-6', 'customer-0', 'sales-order-0', '2026-07-04', '2026-08-04', 20000, 2000),
        ('invoice-7', 'customer-1', 'sales-order-1', '2026-06-12', '2026-07-12', 24000, 3000),
        ('invoice-8', 'customer-2', None, '2026-05-20', '2026-06-20', 28000, None),
    )
    # fmt: on
    for invoice_row in sales_invoice_rows:
        invoice_vals = {
            k: v
            for k, v in zip(sales_invoice_fields, invoice_row[1:], strict=True)
            if v is not None
        }
        seeded.make("invoice", invoice_row[0], **invoice_vals)
    sales_payment_fields = ("invoice", "paid_on", "amount_cents", "method")
    # fmt: off
    sales_payment_rows = (
        ('payment-0', 'invoice-0', '2026-05-06', 1000, 'bank'),
        ('payment-1', 'invoice-1', '2026-06-02', 2000, 'card'),
        ('payment-2', 'invoice-2', '2026-06-09', 3000, None),
        ('payment-3', 'invoice-3', '2026-06-16', 1000, 'bank'),
        ('payment-4', 'invoice-4', '2026-06-23', 2000, 'card'),
        ('payment-5', 'invoice-5', '2026-06-27', 3000, None),
        ('payment-6', 'invoice-6', '2026-07-04', 1000, 'bank'),
        ('payment-7', 'invoice-7', '2026-06-12', 2000, 'card'),
        ('payment-8', 'invoice-8', '2026-05-20', 3000, None),
    )
    # fmt: on
    for payment_row in sales_payment_rows:
        payment_vals = {
            k: v
            for k, v in zip(sales_payment_fields, payment_row[1:], strict=True)
            if v is not None
        }
        seeded.make("payment", payment_row[0], **payment_vals)
    sales_expense_fields = ("category", "incurred_on", "amount_cents", "supplier_name", "notes")
    # fmt: off
    sales_expense_rows = (
        ('expense-0', 'cultures', '2026-05-06', 5000, 'supplier name 0', 'notes 0'),
        ('expense-1', 'packaging', '2026-06-02', 7000, 'supplier name 1', 'notes 1'),
        ('expense-2', 'utilities', '2026-06-09', 9000, None, None),
        ('expense-3', 'maintenance', '2026-06-16', 5000, 'supplier name 3', 'notes 3'),
        ('expense-4', 'labour', '2026-06-23', 7000, 'supplier name 4', 'notes 4'),
        ('expense-5', 'transport', '2026-06-27', 9000, None, None),
        ('expense-6', 'other', '2026-07-04', 5000, 'supplier name 6', 'notes 6'),
        ('expense-7', 'cultures', '2026-06-12', 7000, 'supplier name 7', 'notes 7'),
        ('expense-8', 'packaging', '2026-05-20', 9000, None, None),
    )
    # fmt: on
    for expense_row in sales_expense_rows:
        expense_vals = {
            k: v
            for k, v in zip(sales_expense_fields, expense_row[1:], strict=True)
            if v is not None
        }
        seeded.make("expense", expense_row[0], **expense_vals)
    sales_standing_order_fields = (
        "customer",
        "product_name",
        "units",
        "unit_price_cents",
        "weekday",
        "starts_on",
        "ends_on",
    )
    # fmt: off
    sales_standing_order_rows = (
        ('standing-order-0', 'customer-0', 'product name 0', 3, 1500, 'monday', '2026-05-06',
            '2026-12-31'),
        ('standing-order-1', 'customer-1', 'product name 1', 11, 1800, 'tuesday',
            '2026-06-02', '2027-01-31'),
        ('standing-order-2', 'customer-2', 'product name 2', 19, 2100, 'wednesday',
            '2026-06-09', '2027-02-28'),
        ('standing-order-3', 'customer-0', 'product name 3', 27, 1500, 'thursday',
            '2026-06-16', '2026-12-31'),
        ('standing-order-4', 'customer-1', 'product name 4', 35, 1800, 'friday', '2026-06-23',
            '2027-01-31'),
        ('standing-order-5', 'customer-2', 'product name 5', 43, 2100, 'saturday',
            '2026-06-27', '2027-02-28'),
        ('standing-order-6', 'customer-0', 'product name 6', 51, 1500, 'sunday', '2026-07-04',
            '2026-12-31'),
        ('standing-order-7', 'customer-1', 'product name 7', 59, 1800, 'monday', '2026-06-12',
            '2027-01-31'),
        ('standing-order-8', 'customer-2', 'product name 8', 67, 2100, 'tuesday',
            '2026-05-20', '2027-02-28'),
    )
    # fmt: on
    for sorder_row in sales_standing_order_rows:
        sorder_vals = {
            k: v
            for k, v in zip(sales_standing_order_fields, sorder_row[1:], strict=True)
            if v is not None
        }
        seeded.make("standing_order", sorder_row[0], **sorder_vals)
    for order_line_code, order_line_target in [
        ("order-line-1", "cancelled"),
        ("order-line-2", "allocated"),
        ("order-line-4", "allocated"),
        ("order-line-5", "cancelled"),
        ("order-line-7", "cancelled"),
        ("order-line-8", "allocated"),
    ]:
        seeded.move("order_line", order_line_code, order_line_target, actor=QA)
    for payment_code, payment_target in [
        ("payment-1", "void"),
        ("payment-2", "void"),
        ("payment-4", "void"),
        ("payment-5", "void"),
        ("payment-7", "void"),
        ("payment-8", "void"),
    ]:
        seeded.move("payment", payment_code, payment_target, actor=QA)
    for expense_code, expense_target in [
        ("expense-1", "void"),
        ("expense-2", "approved"),
        ("expense-4", "approved"),
        ("expense-5", "void"),
        ("expense-7", "void"),
        ("expense-8", "approved"),
    ]:
        seeded.move("expense", expense_code, expense_target, actor=QA)
    for standing_order_code, standing_order_target in [
        ("standing-order-1", "cancelled"),
        ("standing-order-2", "paused"),
        ("standing-order-4", "paused"),
        ("standing-order-5", "cancelled"),
        ("standing-order-7", "cancelled"),
        ("standing-order-8", "paused"),
    ]:
        seeded.move("standing_order", standing_order_code, standing_order_target, actor=QA)


def test_sales_integrity_previous_month(seeded: SeedStore) -> None:
    _sales_scenario(seeded)
    may_report = sales_integrity_report(seeded, "2026-05")
    assert section(may_report, "order_line")["oline_period_count"] == 9
    assert section(may_report, "order_line")["oline_live_count"] == 6
    assert section(may_report, "invoice")["invoice_period_count"] == 2
    assert section(may_report, "invoice")["invoice_live_count"] == 2
    assert section(may_report, "payment")["payment_period_count"] == 2
    assert section(may_report, "payment")["payment_live_count"] == 1
    assert section(may_report, "expense")["expense_period_count"] == 2
    assert section(may_report, "expense")["expense_live_count"] == 1
    assert section(may_report, "standing_order")["sorder_period_count"] == 2
    assert section(may_report, "standing_order")["sorder_live_count"] == 1
