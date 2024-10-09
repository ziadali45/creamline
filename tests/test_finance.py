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
    finance_cli = cli_admin.group("finance")
    finance_cli.add(
        "vat-return",
        "vat-q2",
        period="2026-Q2",
        output_tax_cents=120000,
        input_tax_cents=45000,
    )
    finance_cli.run("vat-return", "transition", "vat-q2", "filed")
    position = finance_cli.json("vat-position")
    assert position["net_cents"] == 75000
    finance_cli.add(
        "bank-transaction",
        "bank-1",
        booked_on="2026-06-04",
        amount_cents=-1500,
        description="BANK FEE",
    )
    unmatched = finance_cli.json("unmatched-bank")
    assert unmatched["count"] == 1
    assert unmatched["total_cents"] == -1500
    summary = finance_cli.json("summary")
    assert summary["vat_net_filed_cents"] == 75000


def test_payment_plan_split_pay_and_complete(seeded: SeedStore) -> None:
    seed_customer_invoice(seeded)  # inv-1, 10000 cents
    seeded.make(
        "payment",
        "pay-0",
        invoice="inv-1",
        paid_on="2026-06-03",
        amount_cents=1,
    )
    from datetime import date

    from creamline.domain_payment_plans import (
        create_payment_plan,
        pay_instalment,
        plan_position,
        split_instalments,
    )

    assert split_instalments(9999, 3) == [3333, 3333, 3333]
    assert split_instalments(10000, 3) == [3334, 3333, 3333]
    result = create_payment_plan(seeded, "plan-1", "inv-1", 3, date(2026, 7, 1), 30, "mia")
    assert result["total_cents"] == 9999
    assert [row["amount_cents"] for row in result["schedule"]] == [3333, 3333, 3333]  # type: ignore[union-attr]
    assert [row["due_on"] for row in result["schedule"]] == [  # type: ignore[union-attr]
        "2026-07-01",
        "2026-07-31",
        "2026-08-30",
    ]
    with refuses("plan_already_active"):
        create_payment_plan(seeded, "plan-2", "inv-1", 2, date(2026, 7, 1), 30, "mia")
    with refuses("instalment_payment_invalid"):
        pay_instalment(seeded, "plan-1-i1", 3334, date(2026, 7, 1), "mia")
    paid = pay_instalment(seeded, "plan-1-i1", 1000, date(2026, 7, 1), "mia")
    assert paid["remaining_cents"] == 2333
    assert seeded.get("invoice", "inv-1")["paid_cents"] == 1001
    pay_instalment(seeded, "plan-1-i1", 2333, date(2026, 7, 2), "mia")
    assert seeded.get("plan_instalment", "plan-1-i1")["status"] == "paid"
    position = plan_position(seeded, "plan-1", date(2026, 8, 15))
    assert position["paid_cents"] == 3333
    assert position["overdue_instalments"] == ["plan-1-i2"]
    pay_instalment(seeded, "plan-1-i2", 3333, date(2026, 8, 15), "mia")
    final = pay_instalment(seeded, "plan-1-i3", 3333, date(2026, 8, 30), "mia")
    assert final["plan_completed"] is True
    assert seeded.get("payment_plan", "plan-1")["status"] == "completed"
    assert seeded.get("invoice", "inv-1")["status"] == "paid"


def test_payment_plan_cli(cli_admin: Cli) -> None:
    finance_cli = cli_admin.group("finance")
    cli_admin.add("sales", "customer", "deli", name="Deli Co")
    cli_admin.add(
        "sales",
        "invoice",
        "inv-1",
        customer="deli",
        issued_on="2026-06-01",
        due_on="2026-06-15",
        amount_cents=10000,
    )
    created = finance_cli.json(
        "create-plan",
        "plan-1",
        "--invoice",
        "inv-1",
        "--instalments",
        "3",
        "--first-due",
        "2026-07-01",
    )
    assert created["total_cents"] == 10000
    assert [row["amount_cents"] for row in created["schedule"]] == [3334, 3333, 3333]
    paid = finance_cli.json(
        "pay-instalment",
        "plan-1-i1",
        "--amount-cents",
        "3334",
        "--on",
        "2026-07-01",
    )
    assert paid["remaining_cents"] == 0
    position = finance_cli.json("plan-position", "plan-1")
    assert position["paid_cents"] == 3334
    assert position["status"] == "active"
