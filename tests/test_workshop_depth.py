"""Workshop depth: inspections, tool loans, part receipts."""

from __future__ import annotations

from datetime import date

from conftest import (
    ADMIN,
    MAKER,
    Cli,
    SeedStore,
    add_equipment,
    ensure_equipment,
    refuses,
    seed_equipment,
    seeder,
)
from test_workshop import seed_issue, seed_order, seed_part

from creamline.domain_workshop_depth import inspection_due, part_receipts, tool_loans

seed_inspection = seeder(
    "equipment_inspection",
    {
        "equipment": "past-1",
        "inspected_on": "2026-06-01",
        "next_due_on": "2026-09-01",
        "checklist": "guard-and-interlock v3",
        "result": "pass",
    },
    code="insp-1",
    needs=(ensure_equipment,),
)
seed_loan = seeder(
    "tool_loan",
    {
        "tool_name": "torque wrench",
        "borrower": "mia",
        "loaned_on": "2026-06-10",
        "due_on": "2026-06-12",
    },
    code="loan-1",
)
seed_receipt = seeder(
    "part_receipt",
    {
        "part": "gasket-1",
        "units": 4,
        "received_on": "2026-06-05",
        "unit_cost_cents": 1300,
        "supplier_name": "SealCo",
    },
    code="receipt-1",
)


def test_inspection_findings_must_be_consistent(seeded: SeedStore) -> None:
    with refuses("inspection_pass_with_defects"):
        seed_inspection(seeded, "insp-bad", defect_count=2)
    with refuses("inspection_notes_required"):
        seed_inspection(seeded, "insp-unsafe", result="unsafe", defect_count=1)
    with refuses("inspection_defect_count_missing"):
        seed_inspection(seeded, "insp-vague", result="defects_found", notes="something rattles")
    with refuses("inspection_due_not_after"):
        seed_inspection(seeded, "insp-window", next_due_on="2026-06-01")
    seed_inspection(seeded)
    seeded.move("equipment_inspection", "insp-1", "verified", actor=ADMIN)
    seed_equipment(seeded, "press-1", name="Press 1", kind="press")
    report = inspection_due(seeded, date(2026, 8, 20))
    assert report["inspected_equipment"] == 1
    assert report["due_within_30d"] == 1
    assert report["overdue"] == 0
    assert report["never_inspected"] == ["press-1"]
    assert report["unsafe_equipment"] == []
    seed_inspection(
        seeded,
        "insp-2",
        inspected_on="2026-08-25",
        next_due_on="2026-11-25",
        result="unsafe",
        defect_count=1,
        notes="guard interlock bypassed",
    )
    seeded.move("equipment_inspection", "insp-2", "verified", actor=ADMIN)
    latest = inspection_due(seeded, date(2026, 9, 15))
    assert latest["unsafe_equipment"] == ["past-1"]
    assert latest["overdue"] == 0  # newer inspection supersedes the old due date
    assert latest["equipment"][0]["result"] == "unsafe"  # type: ignore[index]


def test_tool_out_once_and_overdue_named(seeded: SeedStore) -> None:
    seed_loan(seeded)
    with refuses("tool_already_out"):
        seed_loan(seeded, "loan-2", tool_name="Torque Wrench", borrower="quinn")
    with refuses("tool_loan_window"):
        seed_loan(seeded, "loan-early", tool_name="multimeter", due_on="2026-06-09")
    seed_loan(seeded, "loan-meter", tool_name="multimeter", borrower="quinn", due_on="2026-06-20")
    report = tool_loans(seeded, date(2026, 6, 15))
    assert report["tools_out"] == 2
    assert report["overdue_loans"] == 1
    first = report["loans"][0]  # type: ignore[index]
    assert first["tool_name"] == "torque wrench"
    assert first["days_overdue"] == 3
    assert first["days_out"] == 5
    assert report["borrowers"] == ["mia", "quinn"]
    seeded.move("tool_loan", "loan-1", "returned")
    seed_loan(seeded, "loan-3", borrower="ada", loaned_on="2026-06-15", due_on="2026-06-16")
    seeded.move("tool_loan", "loan-meter", "lost")
    after = tool_loans(seeded, date(2026, 6, 15))
    assert after["tools_out"] == 1
    assert after["lost_tools"] == ["multimeter"]


def test_receipt_moves_stock_and_void_reverses(seeded: SeedStore) -> None:
    seed_part(seeded)  # 6 in stock
    seed_receipt(seeded)
    assert seeded.get("spare_part", "gasket-1")["stock_count"] == 10
    seed_receipt(seeded, "receipt-2", units=2, received_on="2026-06-20", unit_cost_cents=1250)
    assert seeded.get("spare_part", "gasket-1")["stock_count"] == 12
    report = part_receipts(seeded, "2026-06")
    assert report["receipt_count"] == 2
    assert report["units_received"] == 6
    assert report["spend_cents"] == 4 * 1300 + 2 * 1250
    assert report["suppliers"] == ["SealCo"]
    assert part_receipts(seeded, "2026-07")["receipt_count"] == 0
    seeded.move("part_receipt", "receipt-2", "void")
    assert seeded.get("spare_part", "gasket-1")["stock_count"] == 10
    seed_order(seeded)
    seed_issue(seeded, "issue-big", units=8)
    assert seeded.get("spare_part", "gasket-1")["stock_count"] == 2
    with refuses("receipt_void_below_stock"):
        seeded.move("part_receipt", "receipt-1", "void")
    assert seeded.get("spare_part", "gasket-1")["stock_count"] == 2
    seeded.move("spare_part", "gasket-1", "obsolete")
    with refuses("receipt_obsolete_part"):
        seed_receipt(seeded, "receipt-3", received_on="2026-06-25")


def test_workshop_depth_cli(cli_admin: Cli) -> None:
    add_equipment(cli_admin)
    workshop = cli_admin.group("workshop")
    workshop.ok(
        "equipment-inspection",
        "add",
        "--code",
        "insp-cli",
        "--equipment",
        "past-1",
        "--inspected-on",
        "2026-06-01",
        "--next-due-on",
        "2026-09-01",
        "--checklist",
        "guard-and-interlock v3",
        "--result",
        "pass",
        actor=MAKER,
    )
    workshop.ok("equipment-inspection", "transition", "insp-cli", "verified")
    due = workshop.json("inspection-due", "--on", "2026-08-20")
    assert due["inspected_equipment"] == 1
    assert due["due_within_30d"] == 1
    workshop.ok(
        "tool-loan",
        "add",
        "--code",
        "loan-cli",
        "--tool-name",
        "torque wrench",
        "--borrower",
        "mia",
        "--loaned-on",
        "2026-06-10",
        "--due-on",
        "2026-06-12",
    )
    loans = workshop.json("tool-loans", "--on", "2026-06-15")
    assert loans["overdue_loans"] == 1
    assert workshop.json("part-receipts", "2026-06")["receipt_count"] == 0
