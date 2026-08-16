"""Finance integrity: credit notes, payment plans, instalments, journals, and dunning agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_finance_integrity import finance_integrity_report


def _finance_scenario(seeded: SeedStore) -> None:
    finance_customer_fields = ("name", "channel", "email", "credit_limit_cents")
    # fmt: off
    finance_customer_rows = (
        ('customer-0', 'name 0', 'wholesale', 'email 0', 9000000),
        ('customer-1', 'name 1', 'retail', 'email 1', 9000000),
        ('customer-2', 'name 2', None, None, 9000000),
    )
    # fmt: on
    for customer_row in finance_customer_rows:
        customer_vals = {
            k: v
            for k, v in zip(finance_customer_fields, customer_row[1:], strict=True)
            if v is not None
        }
        seeded.make("customer", customer_row[0], **customer_vals)
    finance_invoice_fields = ("customer", "issued_on", "due_on", "amount_cents", "paid_cents")
    # fmt: off
    finance_invoice_rows = (
        ('invoice-0', 'customer-0', '2026-04-01', '2026-05-01', 50000, 0),
        ('invoice-1', 'customer-1', '2026-04-02', '2026-05-02', 60000, 0),
        ('invoice-2', 'customer-2', '2026-04-03', '2026-05-03', 70000, 0),
    )
    # fmt: on
    for invoice_row in finance_invoice_rows:
        invoice_vals = {
            k: v
            for k, v in zip(finance_invoice_fields, invoice_row[1:], strict=True)
            if v is not None
        }
        seeded.make("invoice", invoice_row[0], **invoice_vals)
    finance_credit_note_fields = ("invoice", "issued_on", "amount_cents", "reason")
    # fmt: off
    finance_credit_note_rows = (
        ('credit-note-0', 'invoice-0', '2026-05-06', 1000, 'damaged'),
        ('credit-note-1', 'invoice-1', '2026-06-02', 2000, 'short_delivery'),
        ('credit-note-2', 'invoice-2', '2026-06-09', 3000, 'quality'),
        ('credit-note-3', 'invoice-0', '2026-06-16', 1000, 'pricing'),
        ('credit-note-4', 'invoice-1', '2026-06-23', 2000, 'other'),
        ('credit-note-5', 'invoice-2', '2026-06-27', 3000, 'damaged'),
        ('credit-note-6', 'invoice-0', '2026-07-04', 1000, 'short_delivery'),
        ('credit-note-7', 'invoice-1', '2026-06-12', 2000, 'quality'),
        ('credit-note-8', 'invoice-2', '2026-05-20', 3000, 'pricing'),
    )
    # fmt: on
    for cnote_row in finance_credit_note_rows:
        cnote_vals = {
            k: v
            for k, v in zip(finance_credit_note_fields, cnote_row[1:], strict=True)
            if v is not None
        }
        seeded.make("credit_note", cnote_row[0], **cnote_vals)
    # fmt: off
    finance_payment_plan_fields = (
        'invoice', 'total_cents', 'instalments', 'first_due_on', 'interval_days',
    )
    # fmt: on
    # fmt: off
    finance_payment_plan_rows = (
        ('payment-plan-0', 'invoice-0', 30000, 3, '2026-05-06', 30),
        ('payment-plan-1', 'invoice-1', 36000, 3, '2026-06-02', 30),
        ('payment-plan-2', 'invoice-2', 42000, 3, '2026-06-09', 30),
        ('payment-plan-3', 'invoice-0', 30000, 3, '2026-06-16', 30),
        ('payment-plan-4', 'invoice-1', 36000, 3, '2026-06-23', 30),
        ('payment-plan-5', 'invoice-2', 42000, 3, '2026-06-27', 30),
        ('payment-plan-6', 'invoice-0', 30000, 3, '2026-07-04', 30),
        ('payment-plan-7', 'invoice-1', 36000, 3, '2026-06-12', 30),
        ('payment-plan-8', 'invoice-2', 42000, 3, '2026-05-20', 30),
    )
    # fmt: on
    for pplan_row in finance_payment_plan_rows:
        pplan_vals = {
            k: v
            for k, v in zip(finance_payment_plan_fields, pplan_row[1:], strict=True)
            if v is not None
        }
        seeded.make("payment_plan", pplan_row[0], **pplan_vals)
    finance_plan_instalment_fields = ("plan", "sequence", "due_on", "amount_cents", "paid_cents")
    # fmt: off
    finance_plan_instalment_rows = (
        ('plan-instalment-0', 'payment-plan-0', 1, '2026-05-06', 10000, 0),
        ('plan-instalment-1', 'payment-plan-1', 2, '2026-06-02', 12000, 500),
        ('plan-instalment-2', 'payment-plan-2', 3, '2026-06-09', 14000, 1000),
        ('plan-instalment-3', 'payment-plan-3', 1, '2026-06-16', 10000, 0),
        ('plan-instalment-4', 'payment-plan-4', 2, '2026-06-23', 12000, 500),
        ('plan-instalment-5', 'payment-plan-5', 3, '2026-06-27', 14000, 1000),
        ('plan-instalment-6', 'payment-plan-6', 1, '2026-07-04', 10000, 0),
        ('plan-instalment-7', 'payment-plan-7', 2, '2026-06-12', 12000, 500),
        ('plan-instalment-8', 'payment-plan-8', 3, '2026-05-20', 14000, 1000),
    )
    # fmt: on
    for pinstalment_row in finance_plan_instalment_rows:
        pinstalment_vals = {
            k: v
            for k, v in zip(finance_plan_instalment_fields, pinstalment_row[1:], strict=True)
            if v is not None
        }
        seeded.make("plan_instalment", pinstalment_row[0], **pinstalment_vals)
    finance_journal_entry_fields = ("posted_on", "memo", "source")
    # fmt: off
    finance_journal_entry_rows = (
        ('journal-entry-0', '2026-05-06', 'memo 0', 'manual'),
        ('journal-entry-1', '2026-06-02', 'memo 1', 'accrual'),
        ('journal-entry-2', '2026-06-09', 'memo 2', 'depreciation'),
        ('journal-entry-3', '2026-06-16', 'memo 3', 'correction'),
        ('journal-entry-4', '2026-06-23', 'memo 4', 'opening'),
        ('journal-entry-5', '2026-06-27', 'memo 5', 'manual'),
        ('journal-entry-6', '2026-07-04', 'memo 6', 'accrual'),
        ('journal-entry-7', '2026-06-12', 'memo 7', 'depreciation'),
        ('journal-entry-8', '2026-05-20', 'memo 8', 'correction'),
    )
    # fmt: on
    for jentry_row in finance_journal_entry_rows:
        jentry_vals = {
            k: v
            for k, v in zip(finance_journal_entry_fields, jentry_row[1:], strict=True)
            if v is not None
        }
        seeded.make("journal_entry", jentry_row[0], **jentry_vals)
    finance_dunning_notice_fields = ("invoice", "sent_on", "level", "channel", "fee_cents")
    # fmt: off
    finance_dunning_notice_rows = (
        ('dunning-notice-0', 'invoice-0', '2026-06-01', 1, 'email', 0),
        ('dunning-notice-1', 'invoice-1', '2026-06-02', 1, 'post', 0),
        ('dunning-notice-2', 'invoice-2', '2026-06-03', 1, 'phone', 0),
        ('dunning-notice-3', 'invoice-0', '2026-06-10', 2, 'email', 500),
        ('dunning-notice-4', 'invoice-1', '2026-06-11', 2, 'post', 500),
        ('dunning-notice-5', 'invoice-2', '2026-06-12', 2, 'phone', 500),
        ('dunning-notice-6', 'invoice-0', '2026-06-20', 3, 'email', 1000),
        ('dunning-notice-7', 'invoice-1', '2026-06-21', 3, 'post', 1000),
        ('dunning-notice-8', 'invoice-2', '2026-06-22', 3, 'phone', 1000),
    )
    # fmt: on
    for dnotice_row in finance_dunning_notice_rows:
        dnotice_vals = {
            k: v
            for k, v in zip(finance_dunning_notice_fields, dnotice_row[1:], strict=True)
            if v is not None
        }
        seeded.make("dunning_notice", dnotice_row[0], **dnotice_vals)
    finance_bank_transaction_fields = ("booked_on", "amount_cents", "description")
    # fmt: off
    finance_bank_transaction_rows = (
        ('bank-transaction-0', '2026-05-06', 15000, 'description 0'),
        ('bank-transaction-1', '2026-06-02', 18000, 'description 1'),
        ('bank-transaction-2', '2026-06-09', 21000, 'description 2'),
        ('bank-transaction-3', '2026-06-16', 15000, 'description 3'),
        ('bank-transaction-4', '2026-06-23', 18000, 'description 4'),
        ('bank-transaction-5', '2026-06-27', 21000, 'description 5'),
        ('bank-transaction-6', '2026-07-04', 15000, 'description 6'),
        ('bank-transaction-7', '2026-06-12', 18000, 'description 7'),
        ('bank-transaction-8', '2026-05-20', 21000, 'description 8'),
    )
    # fmt: on
    for btransaction_row in finance_bank_transaction_rows:
        btransaction_vals = {
            k: v
            for k, v in zip(finance_bank_transaction_fields, btransaction_row[1:], strict=True)
            if v is not None
        }
        seeded.make("bank_transaction", btransaction_row[0], **btransaction_vals)
    for dunning_notice_code, dunning_notice_target in [
        ("dunning-notice-1", "void"),
        ("dunning-notice-2", "acknowledged"),
        ("dunning-notice-4", "acknowledged"),
        ("dunning-notice-5", "void"),
        ("dunning-notice-7", "void"),
        ("dunning-notice-8", "acknowledged"),
    ]:
        seeded.move("dunning_notice", dunning_notice_code, dunning_notice_target, actor=QA)
    for journal_entry_code, journal_entry_target in [
        ("journal-entry-1", "void"),
        ("journal-entry-2", "approved"),
        ("journal-entry-4", "approved"),
        ("journal-entry-5", "void"),
        ("journal-entry-7", "void"),
        ("journal-entry-8", "approved"),
    ]:
        seeded.move("journal_entry", journal_entry_code, journal_entry_target, actor=QA)
    for plan_instalment_code, plan_instalment_target in [
        ("plan-instalment-1", "missed"),
        ("plan-instalment-2", "waived"),
        ("plan-instalment-4", "missed"),
        ("plan-instalment-5", "waived"),
        ("plan-instalment-7", "missed"),
        ("plan-instalment-8", "waived"),
    ]:
        seeded.move("plan_instalment", plan_instalment_code, plan_instalment_target, actor=QA)
    for payment_plan_code, payment_plan_target in [
        ("payment-plan-1", "defaulted"),
        ("payment-plan-2", "cancelled"),
        ("payment-plan-4", "defaulted"),
        ("payment-plan-5", "cancelled"),
        ("payment-plan-7", "defaulted"),
        ("payment-plan-8", "cancelled"),
    ]:
        seeded.move("payment_plan", payment_plan_code, payment_plan_target, actor=QA)
    for credit_note_code, credit_note_target in [
        ("credit-note-1", "void"),
        ("credit-note-2", "issued"),
        ("credit-note-4", "issued"),
        ("credit-note-5", "void"),
        ("credit-note-7", "void"),
        ("credit-note-8", "issued"),
    ]:
        seeded.move("credit_note", credit_note_code, credit_note_target, actor=QA)


def test_finance_integrity_previous_month(seeded: SeedStore) -> None:
    _finance_scenario(seeded)
    may_report = finance_integrity_report(seeded, "2026-05")
    assert section(may_report, "credit_note")["cnote_period_count"] == 2
    assert section(may_report, "credit_note")["cnote_live_count"] == 2
    assert section(may_report, "payment_plan")["pplan_period_count"] == 2
    assert section(may_report, "payment_plan")["pplan_live_count"] == 1
    assert section(may_report, "plan_instalment")["pinstalment_period_count"] == 2
    assert section(may_report, "plan_instalment")["pinstalment_live_count"] == 1
    assert section(may_report, "journal_entry")["jentry_period_count"] == 2
    assert section(may_report, "journal_entry")["jentry_live_count"] == 2
    assert section(may_report, "dunning_notice")["dnotice_period_count"] == 0
    assert section(may_report, "dunning_notice")["dnotice_live_count"] == 0
    assert section(may_report, "bank_transaction")["btransaction_period_count"] == 2
    assert section(may_report, "bank_transaction")["btransaction_live_count"] == 2
