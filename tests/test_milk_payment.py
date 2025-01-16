"""Milk payment: run building, deductions, bonuses, advices, reports."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, QA, Cli, SeedStore, refuses, seeder
from test_intake import seed_load
from test_suppliers import seed_contract, seed_supplier

from creamline.domain_milk_payment import build_payment_run
from creamline.domain_milk_payment_reports import (
    bonus_ledger,
    deduction_register,
    payment_run_detail,
    supplier_payment_history,
    unpaid_runs,
)

seed_deduction = seeder(
    "quality_deduction",
    {
        "supplier": "hill-farm",
        "period": "2026-06",
        "reason": "somatic_cell",
        "amount_cents": 1500,
        "loads_affected": 1,
        "evidence": "test-77",
    },
    code="ded-1",
)
seed_bonus = seeder(
    "volume_bonus",
    {
        "supplier": "hill-farm",
        "period": "2026-06",
        "threshold_ml": 4_000_000,
        "delivered_ml": 4_200_000,
        "rate_cents_per_litre": 1,
        "earned_cents": 4200,
    },
    code="bonus-1",
)


def _payable_june(seeded: SeedStore) -> None:
    seed_supplier(seeded)
    seed_contract(seeded)
    seeded.transition("contract", "hill-2026", "approved", ADMIN)
    seed_load(seeded)
    seeded.transition("milk_intake", "load-001", "accepted", QA)


def test_build_run_prices_loads_and_applies_deductions_and_bonus(seeded: SeedStore) -> None:
    _payable_june(seeded)
    seed_deduction(seeded)
    seed_bonus(seeded)
    result = build_payment_run(seeded, "2026-06", MAKER, run_on=date(2026, 7, 5))
    # 4,200 litres at 44c (42 base + 400bp composition premium).
    assert result["run"] == "pay-2026-06"
    assert result["load_count"] == 1
    assert result["supplier_count"] == 1
    assert result["total_cents"] == 184_800 + 4_200 - 1_500
    line = seeded.get("supplier_payment_line", "pay-2026-06-hill-farm")
    assert line["gross_cents"] == 184_800
    assert line["weighted_fat_bp"] == 390
    assert line["weighted_protein_bp"] == 330
    assert line["net_cents"] == 187_500
    assert seeded.get("quality_deduction", "ded-1")["status"] == "applied"
    assert seeded.get("volume_bonus", "bonus-1")["status"] == "paid"
    detail = payment_run_detail(seeded, "pay-2026-06")
    assert detail["reconciles"] is True
    assert detail["deduction_share_bp"] == 81
    assert detail["lines"][0]["advised"] is False


def test_build_run_refuses_empty_unpriced_and_duplicate(seeded: SeedStore) -> None:
    seed_supplier(seeded)
    with refuses("payment_run_empty"):
        build_payment_run(seeded, "2026-06", MAKER)
    seed_load(seeded)
    seeded.transition("milk_intake", "load-001", "accepted", QA)
    with refuses("payment_run_unpriced_loads"):
        build_payment_run(seeded, "2026-06", MAKER)
    seed_contract(seeded)
    seeded.transition("contract", "hill-2026", "approved", ADMIN)
    build_payment_run(seeded, "2026-06", MAKER)
    with refuses("payment_run_already_exists"):
        build_payment_run(seeded, "2026-06", MAKER)
    seeded.transition("milk_payment_run", "pay-2026-06", "void", MAKER)
    rebuilt = build_payment_run(seeded, "2026-06", MAKER)
    assert rebuilt["run"] == "pay-2026-06-2"


def test_run_approval_segregation_and_advice_rules(seeded: SeedStore) -> None:
    _payable_june(seeded)
    build_payment_run(seeded, "2026-06", MAKER)
    with refuses("payment_run_not_approved"):
        seeded.make(
            "payment_advice",
            "adv-early",
            line="pay-2026-06-hill-farm",
            issued_on="2026-07-06",
            method="bank_transfer",
            reference="FT-1",
        )
    with refuses("segregation_of_duties"):
        seeded.transition("milk_payment_run", "pay-2026-06", "approved", MAKER)
    seeded.transition("milk_payment_run", "pay-2026-06", "approved", ADMIN)
    advice = seeded.make(
        "payment_advice",
        "adv-1",
        line="pay-2026-06-hill-farm",
        issued_on="2026-07-06",
        method="bank_transfer",
        reference="FT-1",
    )
    assert advice["status"] == "issued"
    with refuses("advice_acknowledged_before_issue"):
        seeded.update("payment_advice", "adv-1", {"acknowledged_on": "2026-07-01"}, MAKER)
    with refuses("advice_dispute_reason"):
        seeded.transition("payment_advice", "adv-1", "disputed", MAKER)
    seeded.update("payment_advice", "adv-1", {"dispute_reason": "fat result contested"}, MAKER)
    seeded.transition("payment_advice", "adv-1", "disputed", MAKER)
    detail = payment_run_detail(seeded, "pay-2026-06")
    assert detail["lines"][0]["disputed"] is True
    seeded.transition("payment_advice", "adv-1", "resolved", QA)
    seeded.transition("milk_payment_run", "pay-2026-06", "paid", ADMIN)
    history = supplier_payment_history(seeded, "hill-farm")
    assert history["paid_cents"] == 184_800
    assert history["outstanding_cents"] == 0
    assert unpaid_runs(seeded, date(2026, 7, 20))["runs"] == []


def test_line_reconciliation_and_duplicate_refusals(seeded: SeedStore) -> None:
    _payable_june(seeded)
    build_payment_run(seeded, "2026-06", MAKER)
    with refuses("payment_line_unreconciled"):
        seeded.make(
            "supplier_payment_line",
            "line-bad",
            run="pay-2026-06",
            supplier="hill-farm",
            gross_cents=100,
            net_cents=99,
        )
    with refuses("out_of_range"):
        seeded.make(
            "supplier_payment_line",
            "line-negative",
            run="pay-2026-06",
            supplier="hill-farm",
            gross_cents=100,
            deductions_cents=150,
            net_cents=-50,
        )
    with refuses("payment_line_duplicate"):
        seeded.make(
            "supplier_payment_line",
            "line-again",
            run="pay-2026-06",
            supplier="hill-farm",
            gross_cents=100,
            net_cents=100,
        )


def test_deduction_and_bonus_validation(seeded: SeedStore) -> None:
    seed_supplier(seeded)
    seed_deduction(seeded, "ded-waived", evidence="")
    with refuses("deduction_waiver_evidence"):
        seeded.transition("quality_deduction", "ded-waived", "waived", ADMIN)
    seed_deduction(seeded, "ded-ok", evidence="lab retest passed")
    waived = seeded.transition("quality_deduction", "ded-ok", "waived", ADMIN)
    assert waived["status"] == "waived"
    with refuses("volume_bonus_unreconciled"):
        seed_bonus(seeded, "bonus-bad", earned_cents=9999)
    below = seed_bonus(seeded, "bonus-below", delivered_ml=3_000_000, earned_cents=0)
    assert below["earned_cents"] == 0
    seed_deduction(seeded)
    register = deduction_register(seeded, "2026-06")
    assert register["by_reason_cents"] == {"somatic_cell": 4500}
    assert register["assessed_cents"] == 3000
    seed_bonus(seeded)
    ledger = bonus_ledger(seeded, "2026-06")
    assert ledger["earned_cents"] == 4200
    assert ledger["bonuses"][0]["attainment_bp"] == 10500


def test_unpaid_runs_ageing(seeded: SeedStore) -> None:
    _payable_june(seeded)
    build_payment_run(seeded, "2026-06", MAKER, run_on=date(2026, 7, 5))
    report = unpaid_runs(seeded, date(2026, 7, 20))
    assert report["outstanding_cents"] == 184_800
    assert report["approved_cents"] == 0
    assert report["runs"][0]["age_days"] == 15
    seeded.transition("milk_payment_run", "pay-2026-06", "approved", ADMIN)
    assert unpaid_runs(seeded, date(2026, 7, 20))["approved_cents"] == 184_800


def test_payment_commands_through_cli(cli: Cli) -> None:
    cli.add_actor()
    cli.add("suppliers", "supplier", "hill-farm", name="Hill Farm")
    cli.ok("suppliers", "supplier", "transition", "hill-farm", "active")
    cli.add(
        "suppliers",
        "contract",
        "hill-2026",
        supplier="hill-farm",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
        base_price_cents_per_litre=42,
        base_fat_bp=370,
        base_protein_bp=320,
        fat_premium_bp=10,
        protein_premium_bp=20,
    )
    cli.ok("suppliers", "contract", "transition", "hill-2026", "approved")
    cli.add(
        "intake",
        "milk-intake",
        "load-001",
        supplier="hill-farm",
        received_on="2026-06-01",
        volume_ml=4_200_000,
        temperature_mdeg=4200,
        fat_bp=390,
        protein_bp=330,
        somatic_cell_count=180_000,
        bacterial_count=40_000,
        antibiotic="negative",
    )
    cli.ok("intake", "milk-intake", "transition", "load-001", "accepted")
    built = cli.json("suppliers", "build-payment-run", "2026-06")
    assert built["total_cents"] == 184_800
    detail = cli.json("suppliers", "payment-run", "pay-2026-06")
    assert detail["reconciles"] is True
    history = cli.json("suppliers", "payment-history", "hill-farm")
    assert history["outstanding_cents"] == 184_800
    register = cli.json("suppliers", "deduction-register", "2026-06")
    assert register["assessed_cents"] == 0
    ledger = cli.json("suppliers", "bonus-ledger", "2026-06")
    assert ledger["earned_cents"] == 0
    unpaid = cli.json("suppliers", "unpaid-runs")
    assert unpaid["outstanding_cents"] == 184_800
