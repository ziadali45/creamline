"""Finance area: credit notes, VAT periods, bank matching."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore, refuses, seeder

from creamline.domain_finance import finance_summary, vat_net_cents

seed_invoice = seeder(
    "invoice",
    {"customer": "deli", "issued_on": "2026-06-01", "due_on": "2026-06-15", "amount_cents": 10000},
    code="inv-1",
)

seed_credit = seeder(
    "credit_note",
    {"invoice": "inv-1", "issued_on": "2026-06-05", "amount_cents": 2500, "reason": "damaged"},
)


def seed_customer_invoice(seeded: SeedStore) -> None:
    if seeded.find("customer", "deli") is None:
        seeded.make("customer", "deli", name="Deli Co")
    seed_invoice(seeded)


def test_credit_note_reduces_and_void_restores(seeded: SeedStore) -> None:
    seed_customer_invoice(seeded)
    seeded.make("payment", "pay-1", invoice="inv-1", paid_on="2026-06-03", amount_cents=4000)
    seed_credit(seeded, "cn-1")
    seeded.move("credit_note", "cn-1", "issued")
    invoice = seeded.get("invoice", "inv-1")
    assert invoice["amount_cents"] == 7500
    assert invoice["status"] == "part_paid"
    seed_credit(seeded, "cn-2", amount_cents=4000)
    with refuses("credit_exceeds_outstanding"):
        seeded.move("credit_note", "cn-2", "issued")
    seeded.move("credit_note", "cn-2", "void")  # draft void: no invoice move
    assert seeded.get("invoice", "inv-1")["amount_cents"] == 7500
    seeded.move("credit_note", "cn-1", "void")
    assert seeded.get("invoice", "inv-1")["amount_cents"] == 10000


def test_credit_can_settle_invoice(seeded: SeedStore) -> None:
    seed_customer_invoice(seeded)
    seeded.make("payment", "pay-1", invoice="inv-1", paid_on="2026-06-03", amount_cents=7500)
    seed_credit(seeded, "cn-1")
    seeded.move("credit_note", "cn-1", "issued")
    assert seeded.get("invoice", "inv-1")["status"] == "paid"
    seed_credit(seeded, "cn-2", amount_cents=1)
    with refuses("invoice_not_open"):
        seeded.move("credit_note", "cn-2", "issued")


def test_vat_period_unique_and_net(seeded: SeedStore) -> None:
    seeded.make(
        "vat_return", "vat-q2", period="2026-Q2", output_tax_cents=120000, input_tax_cents=45000
    )
    with refuses("vat_period_taken"):
        seeded.make("vat_return", "vat-q2b", period="2026-Q2")
    seeded.move("vat_return", "vat-q2", "filed")
    assert vat_net_cents(seeded.get("vat_return", "vat-q2")) == 75000
    seeded.make(
        "vat_return", "vat-q3", period="2026-Q3", output_tax_cents=10000, input_tax_cents=30000
    )
    seeded.move("vat_return", "vat-q3", "filed")
    summary = finance_summary(seeded, date(2026, 10, 1))
    assert summary["vat_net_filed_cents"] == 55000


def test_bank_matching_exact_and_unclaimed(seeded: SeedStore) -> None:
    seed_customer_invoice(seeded)
    seeded.make("payment", "pay-1", invoice="inv-1", paid_on="2026-06-03", amount_cents=4000)
    seeded.make(
        "bank_transaction",
        "bank-1",
        booked_on="2026-06-04",
        amount_cents=3999,
        description="DELI CO",
        payment="pay-1",
    )
    with refuses("bank_amount_mismatch"):
        seeded.move("bank_transaction", "bank-1", "matched")
    seeded.make(
        "bank_transaction",
        "bank-2",
        booked_on="2026-06-04",
        amount_cents=4000,
        description="DELI CO",
        payment="pay-1",
    )
    seeded.move("bank_transaction", "bank-2", "matched")
    seeded.make(
        "bank_transaction",
        "bank-3",
        booked_on="2026-06-05",
        amount_cents=4000,
        description="DELI CO AGAIN",
        payment="pay-1",
    )
    with refuses("payment_already_matched"):
        seeded.move("bank_transaction", "bank-3", "matched")
    seeded.make(
        "bank_transaction",
        "bank-4",
        booked_on="2026-06-06",
        amount_cents=-1500,
        description="BANK FEE",
    )
    with refuses("bank_match_needs_payment"):
        seeded.move("bank_transaction", "bank-4", "matched")
    summary = finance_summary(seeded, date(2026, 6, 30))
    assert summary["unmatched_bank_count"] == 3
    assert summary["unmatched_bank_cents"] == 3999 + 4000 - 1500


def test_finance_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "finance",
        "vat-return",
        "vat-q2",
        period="2026-Q2",
        output_tax_cents=120000,
        input_tax_cents=45000,
    )
    cli_admin.run("finance", "vat-return", "transition", "vat-q2", "filed")
    position = cli_admin.json("finance", "vat-position")
    assert position["net_cents"] == 75000
    cli_admin.add(
        "finance",
        "bank-transaction",
        "bank-1",
        booked_on="2026-06-04",
        amount_cents=-1500,
        description="BANK FEE",
    )
    unmatched = cli_admin.json("finance", "unmatched-bank")
    assert unmatched["count"] == 1
    assert unmatched["total_cents"] == -1500
    summary = cli_admin.json("finance", "summary")
    assert summary["vat_net_filed_cents"] == 75000
