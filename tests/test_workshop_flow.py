"""Workshop flow: exact order, part, inspection, and loan figures."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_workshop import seed_issue, seed_order, seed_part
from test_workshop_depth import seed_inspection, seed_loan, seed_receipt

from creamline.domain_workshop_flow import workshop_flow_report


def _workshop_scenario(seeded: SeedStore) -> None:
    seed_part(seeded, "gasket-1", stock_count=10)
    seed_order(seeded, "wo-1", opened_on="2026-06-08", due_on="2026-06-12")
    seed_issue(seeded, "issue-1", work_order="wo-1", units=4, issued_on="2026-06-09")
    seeded.move("work_order", "wo-1", "in_progress")
    seeded.update("work_order", "wo-1", completed_on="2026-06-11")
    seeded.move("work_order", "wo-1", "done")
    seed_order(
        seeded,
        "wo-2",
        title="Inspect pump seal",
        priority="low",
        opened_on="2026-06-20",
        due_on="2026-06-25",
    )
    seed_receipt(seeded, "receipt-1", units=6, received_on="2026-06-05")
    seed_inspection(seeded, "insp-1", inspected_on="2026-06-01")
    seed_loan(seeded, "loan-1", loaned_on="2026-06-10", due_on="2026-06-12")


def test_workshop_flow_figures(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    workshop_result = workshop_flow_report(seeded, "2026-06")
    orders = section(workshop_result, "orders")
    assert orders["orders"] == 2
    assert orders["done"] == 1
    assert orders["done_bp"] == 5000
    assert orders["overdue_open_codes"] == ["wo-2"]
    parts = section(workshop_result, "parts")
    assert parts["issued_units"] == 4
    assert parts["issued_value_cents"] == 5_000
    assert parts["received_units"] == 6
    assert parts["net_units"] == 2
    inspections = section(workshop_result, "inspections_loans")
    assert inspections["inspections"] == 1
    assert inspections["loans"] == 1
    assert inspections["overdue_loan_codes"] == ["loan-1"]
    gaps = section(workshop_result, "gaps")
    assert gaps["labour_minutes"] is None


def test_workshop_flow_cli(cli_admin: Cli) -> None:
    workshop = cli_admin.group("workshop")
    report = workshop.json("workshop-flow", "2026-06")
    assert report["orders"]["orders"] == 0
    assert report["parts"]["issued_units"] == 0
