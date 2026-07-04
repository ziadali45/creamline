"""Workshop integrity parts, inspections, and tool loans."""

from __future__ import annotations

from conftest import SeedStore, section
from test_workshop_integrity import _cell, _dist, _workshop_scenario

from creamline.domain_workshop_integrity import workshop_integrity_report


def test_workshop_spare_part_agreement(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    parts = section(report, "parts")
    assert parts["parts"] == 5
    assert parts["parts_by_status"] == {"active": 4, "obsolete": 1}
    assert parts["stock_units"] == 10
    assert parts["stock_value_cents"] == 9000
    assert parts["at_or_below_reorder"] == ["part-belt", "part-seal", "part-valve"]
    assert parts["reorder_shortfall_units"] == 7
    assert parts["issues"] == 4
    assert parts["issues_by_status"] == {"issued": 3, "returned": 1}
    assert parts["issued_units"] == 8
    assert parts["returned_units"] == 1
    assert parts["issue_value_cents"] == 10000
    assert parts["issues_to_closed_orders"] == ["iss1", "iss4"]
    assert parts["receipts"] == 3
    assert parts["receipts_by_status"] == {"recorded": 2, "void": 1}
    assert parts["received_units"] == 8
    assert parts["receipt_value_cents"] == 5550
    assert parts["suppliers"] == ["PartsCo"]
    by_part = _cell(parts, "by_part")
    seal = _cell(by_part, "part-seal")
    assert seal["stock_count"] == 3
    assert seal["stock_value_cents"] == 3000
    assert seal["at_or_below_reorder"] is True
    assert seal["shortfall"] == 2
    assert seal["issued_units"] == 6
    assert seal["returned_units"] == 0
    assert seal["received_units"] == 3
    assert seal["net_movement_units"] == -3
    assert seal["issue_value_cents"] == 6000
    assert seal["receipt_value_cents"] == 3300
    assert seal["work_orders"] == ["wo1", "wo5"]
    assert seal["suppliers"] == ["PartsCo"]
    valve = _cell(by_part, "part-valve")
    assert valve["stock_count"] == 1
    assert valve["shortfall"] == 4
    assert valve["issued_units"] == 2
    assert valve["received_units"] == 0
    assert valve["net_movement_units"] == -2
    belt = _cell(by_part, "part-belt")
    assert belt["stock_count"] == 1
    assert belt["issued_units"] == 0
    assert belt["returned_units"] == 1
    assert belt["net_movement_units"] == 0
    filter_part = _cell(by_part, "part-filter")
    assert filter_part["stock_count"] == 5
    assert filter_part["at_or_below_reorder"] is False
    assert filter_part["received_units"] == 5
    assert filter_part["receipt_value_cents"] == 2250
    old = _cell(by_part, "part-old")
    assert old["status"] == "obsolete"
    assert old["at_or_below_reorder"] is False


def test_workshop_inspection_agreement(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    inspections = section(report, "inspections")
    assert inspections["inspections"] == 5
    assert inspections["by_status"] == {"recorded": 1, "verified": 4}
    assert inspections["by_result"] == {"defects_found": 1, "pass": 3, "unsafe": 1}
    assert inspections["verified_in_period"] == 4
    assert inspections["defect_count"] == 5
    assert inspections["unsafe_codes"] == ["insp3"]
    assert inspections["checklists"] == ["safety"]
    assert _dist(inspections["interval_days"]) == (5, 595, 119, 183, 16, 183)
    assert inspections["covered_equipment"] == ["eq-pasteuriser", "eq-vat"]
    assert inspections["cover_bp"] == 5000
    assert inspections["overdue_equipment"] == ["eq-press"]
    assert inspections["never_verified"] == ["eq-boiler"]
    assert inspections["latest_unsafe_equipment"] == ["eq-press"]
    by_equipment = _cell(inspections, "by_equipment")
    vat = _cell(by_equipment, "eq-vat")
    assert vat["verified_inspections"] == 2
    assert vat["latest_code"] == "insp1"
    assert vat["latest_result"] == "defects_found"
    assert vat["next_due_on"] == "2026-07-02"
    assert vat["inspection_overdue"] is False
    assert vat["defect_count"] == 2
    press = _cell(by_equipment, "eq-press")
    assert press["latest_result"] == "unsafe"
    assert press["inspection_overdue"] is True
    assert press["defect_count"] == 3
    boiler = _cell(by_equipment, "eq-boiler")
    assert boiler["verified_inspections"] == 0
    assert boiler["latest_result"] is None
    assert boiler["next_due_on"] is None
    old = _cell(by_equipment, "eq-old")
    assert old["latest_result"] == "pass"
    assert old["inspection_overdue"] is False


def test_workshop_tool_loan_agreement(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    loans = section(report, "loans")
    assert loans["loans"] == 4
    assert loans["by_status"] == {"loaned": 2, "lost": 1, "returned": 1}
    assert loans["tools"] == ["drill", "ladder", "torque wrench", "wrench"]
    assert loans["borrowers"] == ["Mia", "Sam", "Tom"]
    assert _dist(loans["loan_days"]) == (4, 36, 9, 7, 7, 15)
    assert loans["out_at_period_end"] == ["loan2", "loan4"]
    assert loans["overdue_out"] == ["loan2"]
    assert loans["lost_codes"] == ["loan3"]
    assert loans["returned_codes"] == ["loan1"]
    by_borrower = _cell(loans, "by_borrower")
    mia = _cell(by_borrower, "Mia")
    assert mia["loans"] == 2
    assert mia["by_status"] == {"lost": 1, "returned": 1}
    assert mia["tools"] == ["drill", "wrench"]
    assert mia["overdue_out"] == []
    tom = _cell(by_borrower, "Tom")
    assert tom["loans"] == 1
    assert tom["overdue_out"] == ["loan2"]
    sam = _cell(by_borrower, "Sam")
    assert sam["tools"] == ["ladder"]
    assert sam["by_status"] == {"loaned": 1}


def test_workshop_maintenance_agreement(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    equipment = section(report, "equipment")
    assert equipment["maintenance_due"] == 5
    assert equipment["maintenance_by_status"] == {"done": 2, "pending": 2, "skipped": 1}
    assert equipment["maintenance_by_type"] == {
        "calibrate": 1,
        "inspect": 1,
        "lubricate": 1,
        "repair": 1,
        "replace": 1,
    }
    assert equipment["maintenance_completion_bp"] == 4000
    assert _dist(equipment["maintenance_lateness_days"]) == (2, 1, 0, 0, -1, 2)
    assert equipment["maintenance_cost_cents"] == 15000
    assert equipment["maintenance_overdue"] == ["mt3"]
    by_equipment = _cell(equipment, "by_equipment")
    assert _cell(by_equipment, "eq-press")["maintenance_by_status"] == {"pending": 1}
    assert _cell(by_equipment, "eq-boiler")["maintenance_by_status"] == {"pending": 1}
    assert _cell(by_equipment, "eq-vat")["maintenance_by_status"] == {"done": 1, "skipped": 1}
