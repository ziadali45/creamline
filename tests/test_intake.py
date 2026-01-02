"""Intake area: acceptance limits, rejection notice, valuation, CLI."""

from __future__ import annotations

from conftest import (
    ADMIN,
    LOAD_DEFAULTS,
    MAKER,
    QA,
    Cli,
    add_active_supplier,
    add_load,
    refuses,
    refuses_period,
    refuses_segregation,
    seed_rejection_notice,
    seeder,
)
from test_suppliers import seed_contract, seed_supplier

from creamline.domain_intake import acceptance_failures, load_value_cents
from creamline.store import Store

seed_load = seeder("milk_intake", LOAD_DEFAULTS, code="load-001")


def test_accept_happy_path_and_value(seeded: Store) -> None:
    seed_contract(seeded)
    seeded.transition("contract", "hill-2026", "approved", ADMIN)
    seed_load(seeded)
    assert acceptance_failures(seeded, seeded.get("milk_intake", "load-001")) == []
    accepted = seeded.transition("milk_intake", "load-001", "accepted", QA)
    assert accepted["status"] == "accepted"
    value = load_value_cents(seeded, accepted)
    # 4200 litres at 44c (42 base + premiums) = 184800 cents exact.
    assert value["price_cents_per_litre"] == 44
    assert value["value_cents"] == 184_800


def test_acceptance_names_every_failure(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_load(
        seeded,
        "load-bad",
        temperature_mdeg=9100,
        antibiotic="positive",
        somatic_cell_count=900_000,
        bacterial_count=500_000,
        fat_bp=0,
    )
    with refuses("intake_not_acceptable") as caught:
        seeded.transition("milk_intake", "load-bad", "accepted", QA)
    message = str(caught.value)
    for fragment in ("temperature", "antibiotic", "somatic", "bacterial", "fat"):
        assert fragment in message


def test_inactive_supplier_cannot_be_accepted(seeded: Store) -> None:
    seeded.create("supplier", "new-farm", {"name": "New Farm"}, MAKER)
    seed_load(seeded, "load-new", supplier="new-farm")
    failures = acceptance_failures(seeded, seeded.get("milk_intake", "load-new"))
    assert any("not active" in failure for failure in failures)


def test_rejection_requires_notice(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_load(seeded, "load-hot", temperature_mdeg=12000)
    with refuses("rejection_notice_required"):
        seeded.transition("milk_intake", "load-hot", "rejected", QA)
    seed_rejection_notice(
        seeded,
        "rej-1",
        intake="load-hot",
        reason="temperature 12.0 C on arrival",
        notified_on="2026-06-01",
        actor=QA,
    )
    rejected = seeded.transition("milk_intake", "load-hot", "rejected", QA)
    assert rejected["status"] == "rejected"


def test_intake_test_verification_segregation(seeded: Store) -> None:
    seed_supplier(seeded)
    seed_load(seeded)
    seeded.make(
        "intake_test",
        "t-fat",
        intake="load-001",
        tested_on="2026-06-01",
        test_type="fat",
        result_value=390,
        unit="bp",
        passed=1,
    )
    refuses_segregation(lambda: seeded.transition("intake_test", "t-fat", "verified", MAKER))
    verified = seeded.transition("intake_test", "t-fat", "verified", QA)
    assert verified["status"] == "verified"


def test_intake_cli(cli_admin: Cli) -> None:
    intake_cli = cli_admin.group("intake")
    add_active_supplier(cli_admin)
    add_load(cli_admin)
    accepted = intake_cli.ok("accept", "load-001", actor=QA)
    assert "status: accepted" in accepted.out
    summary = intake_cli.json("summary")
    assert summary["accepted_volume_ml"] == 4_200_000
    assert summary["weighted_fat_bp"] == 390
    quality = intake_cli.json("quality-report")
    assert quality["flagged_count"] == 0
    assert quality["limits"]["max_temperature_mdeg"] == 6000


def test_supplier_statement_prices_accepted_loads(seeded: Store) -> None:
    seed_contract(seeded)
    seeded.transition("contract", "hill-2026", "approved", ADMIN)
    seed_load(seeded, "load-1")
    seeded.transition("milk_intake", "load-1", "accepted", QA)
    seed_load(seeded, "load-2", volume_ml=2_000_000, received_on="2026-06-15")
    seeded.transition("milk_intake", "load-2", "accepted", QA)
    seed_load(seeded, "load-3", received_on="2026-07-01")
    seeded.transition("milk_intake", "load-3", "accepted", QA)
    from creamline.domain_intake import supplier_statement

    statement = supplier_statement(seeded, "hill-farm", "2026-06")
    assert statement["accepted_loads"] == 2
    assert statement["accepted_volume_ml"] == 6_200_000
    assert statement["unpriced_loads"] == []
    # load-1: 4200 l at 44c; load-2: 2000 l at 44c.
    assert statement["total_value_cents"] == 184_800 + 88_000
    assert statement["weighted_fat_bp"] == 390
    july = supplier_statement(seeded, "hill-farm", "2026-07")
    assert july["accepted_loads"] == 1
    refuses_period(lambda: supplier_statement(seeded, "hill-farm", "2026/06"))


def test_quality_report_batches_supplier_reads(seeded: Store) -> None:
    from creamline.domain_intake import quality_report

    seed_supplier(seeded)
    for index in range(6):
        seed_load(seeded, f"load-{index}", temperature_mdeg=9100)
    statements: list[str] = []
    seeded.conn.set_trace_callback(statements.append)
    try:
        report = quality_report(seeded)
    finally:
        seeded.conn.set_trace_callback(None)
    assert report["flagged_count"] == 6
    supplier_reads = [s for s in statements if "supplier" in s.lower()]
    # One batched scan (count + page), never a per-load lookup.
    assert len(supplier_reads) == 2, supplier_reads
    assert not any("WHERE code" in s for s in supplier_reads)
