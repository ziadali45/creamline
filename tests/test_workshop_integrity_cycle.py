"""Workshop integrity cycle, previous period, and edges."""

from __future__ import annotations

from conftest import QA, Cli, SeedStore, section
from test_workshop_integrity import _workshop_scenario

from creamline.domain_workshop_integrity import workshop_integrity_report


def test_workshop_cycle_previous_and_gaps(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    cycle = section(report, "cycle")
    assert cycle["work_orders_opened"] == 5
    assert cycle["completion_bp"] == 4000
    assert cycle["overdue_open"] == ["wo2"]
    assert cycle["service_overdue"] == ["eq-vat"]
    assert cycle["at_or_below_reorder"] == ["part-belt", "part-seal", "part-valve"]
    assert cycle["stock_value_cents"] == 9000
    assert cycle["inspection_cover_bp"] == 5000
    assert cycle["latest_unsafe_equipment"] == ["eq-press"]
    assert cycle["overdue_loans"] == ["loan2"]
    previous = section(report, "previous")
    assert previous["period"] == "2026-05"
    assert previous["work_orders_opened"] == 1
    assert previous["work_orders_done"] == 1
    assert previous["maintenance_due"] == 1
    assert previous["part_issues"] == 1
    assert previous["issued_units"] == 1
    assert previous["part_receipts"] == 1
    assert previous["inspections"] == 1
    assert previous["unsafe_inspections"] == 0
    assert previous["tool_loans"] == 1
    assert previous["work_orders_delta"] == 4
    assert previous["issued_units_delta"] == 7
    gaps = section(report, "gaps")
    assert gaps["labour_minutes"] is None
    assert gaps["downtime_minutes"] is None
    assert gaps["tool_value_cents"] is None
    assert gaps["contractor_cost_cents"] is None
    basis = section(report, "basis")
    assert "last serviced plus service interval" in str(basis["equipment"])
    assert "latest verified inspection" in str(basis["inspections"])
    assert "labour minutes" in str(basis["gaps"])


def test_workshop_integrity_clean_august(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    make("equipment", "eq-aug", name="August Vat", kind="vat", location="vat room",
         installed_on="2024-01-01", service_interval_days=90,
         last_serviced_on="2026-08-01")  # fmt: skip
    make("spare_part", "part-aug", name="August seal", equipment="eq-aug", stock_count=10,
         reorder_level=2, unit_cost_cents=1000)  # fmt: skip
    make("work_order", "wo-aug", equipment="eq-aug", title="Check seal", priority="normal",
         opened_on="2026-08-02", due_on="2026-08-09")  # fmt: skip
    make("part_issue", "iss-aug", work_order="wo-aug", part="part-aug", units=1,
         issued_on="2026-08-02")  # fmt: skip
    move("work_order", "wo-aug", "done", actor=QA)
    seeded.update("work_order", "wo-aug", completed_on="2026-08-03")
    seeded.update("equipment", "eq-aug", last_serviced_on="2026-08-03")
    make("maintenance_task", "mt-aug", equipment="eq-aug", task_type="inspect",
         due_on="2026-08-10", interval_days=0, done_on="2026-08-10",
         cost_cents=2500)  # fmt: skip
    move("maintenance_task", "mt-aug", "done", actor=QA)
    seeded.update("maintenance_task", "mt-aug", interval_days=90)
    make("part_receipt", "rec-aug", part="part-aug", units=2, received_on="2026-08-04",
         unit_cost_cents=1100, supplier_name="PartsCo")  # fmt: skip
    make("equipment_inspection", "insp-aug", equipment="eq-aug", inspected_on="2026-08-05",
         next_due_on="2027-02-05", checklist="safety", result="pass",
         defect_count=0)  # fmt: skip
    move("equipment_inspection", "insp-aug", "verified", actor=QA)
    make("tool_loan", "loan-aug", tool_name="wrench", borrower="Mia",
         loaned_on="2026-08-06", due_on="2026-08-13")  # fmt: skip
    move("tool_loan", "loan-aug", "returned", actor=QA)
    report = workshop_integrity_report(seeded, "2026-08")
    assert section(report, "equipment")["completion_bp"] == 10000
    assert section(report, "equipment")["service_overdue"] == []
    assert section(report, "equipment")["maintenance_completion_bp"] == 10000
    assert section(report, "parts")["stock_units"] == 11
    assert section(report, "parts")["at_or_below_reorder"] == []
    assert section(report, "inspections")["cover_bp"] == 10000
    assert section(report, "inspections")["latest_unsafe_equipment"] == []
    assert section(report, "loans")["overdue_out"] == []
    assert section(report, "cycle")["overdue_open"] == []
    assert section(report, "previous")["work_orders_opened"] == 0


def test_workshop_integrity_empty_period(seeded: SeedStore) -> None:
    report = workshop_integrity_report(seeded, "2026-06")
    assert section(report, "equipment")["equipment"] == 0
    assert section(report, "equipment")["completion_bp"] is None
    assert section(report, "parts")["parts"] == 0
    assert section(report, "parts")["stock_value_cents"] == 0
    assert section(report, "inspections")["cover_bp"] is None
    assert section(report, "loans")["loans"] == 0
    assert section(report, "cycle")["overdue_open"] == []
    assert section(report, "gaps")["labour_minutes"] is None


def test_workshop_integrity_cli(cli_admin: Cli) -> None:
    workshop = cli_admin.group("workshop")
    report = workshop.json("workshop-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["equipment"]["equipment"] == 0
    assert report["gaps"]["downtime_minutes"] is None
    text = workshop.ok("workshop-integrity", "2026-06").out
    assert "labour_minutes" in text


def test_workshop_equipment_detail_cells(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    equipment = section(report, "equipment")
    by_equipment = equipment["by_equipment"]
    assert isinstance(by_equipment, dict)
    pasteuriser = by_equipment["eq-pasteuriser"]
    assert pasteuriser["name"] == "Pasteuriser"
    assert pasteuriser["kind"] == "pasteuriser"
    assert pasteuriser["location"] == "dairy"
    assert pasteuriser["installed_on"] == "2024-01-01"
    assert pasteuriser["service_interval_days"] == 90
    assert pasteuriser["last_serviced_on"] == "2026-04-01"
    assert pasteuriser["work_orders_opened"] == 1
    assert pasteuriser["work_orders_by_status"] == {"in_progress": 1}
    assert pasteuriser["maintenance_due"] == 1
    assert pasteuriser["maintenance_by_status"] == {"done": 1}
    vat = by_equipment["eq-vat"]
    assert vat["name"] == "Vat One"
    assert vat["location"] == "vat room"
    assert vat["installed_on"] == "2024-02-01"
    assert vat["service_interval_days"] == 30
    assert vat["last_serviced_on"] == "2026-05-15"
    press = by_equipment["eq-press"]
    assert press["status"] == "maintenance"
    assert press["service_due_on"] == "2026-07-31"
    assert press["service_overdue"] is False
    assert press["work_orders_opened"] == 1
    assert press["work_orders_by_status"] == {"open": 1}
    boiler = by_equipment["eq-boiler"]
    assert boiler["status"] == "active"
    assert boiler["last_serviced_on"] is None
    assert boiler["work_orders_by_status"] == {"cancelled": 1}
    old = by_equipment["eq-old"]
    assert old["status"] == "retired"
    assert old["service_due_on"] == "2026-04-01"
    assert old["maintenance_due"] == 0


def test_workshop_part_detail_cells(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    parts = section(report, "parts")
    by_part = parts["by_part"]
    assert isinstance(by_part, dict)
    seal = by_part["part-seal"]
    assert seal["name"] == "Vat seal"
    assert seal["equipment"] == "eq-vat"
    assert seal["reorder_level"] == 5
    assert seal["unit_cost_cents"] == 1000
    valve = by_part["part-valve"]
    assert valve["name"] == "Steam valve"
    assert valve["equipment"] == "eq-pasteuriser"
    assert valve["stock_value_cents"] == 2000
    assert valve["issue_value_cents"] == 4000
    assert valve["receipt_value_cents"] == 0
    assert valve["work_orders"] == ["wo2"]
    assert valve["suppliers"] == []
    belt = by_part["part-belt"]
    assert belt["name"] == "Press belt"
    assert belt["stock_value_cents"] == 1500
    assert belt["shortfall"] == 1
    assert belt["work_orders"] == ["wo3"]
    filter_part = by_part["part-filter"]
    assert filter_part["name"] == "Boiler filter"
    assert filter_part["stock_value_cents"] == 2500
    assert filter_part["shortfall"] == 0
    assert filter_part["net_movement_units"] == 5
    assert filter_part["suppliers"] == ["PartsCo"]
    old = by_part["part-old"]
    assert old["stock_count"] == 4
    assert old["stock_value_cents"] == 400
    assert old["issued_units"] == 0
    assert old["received_units"] == 0


def test_workshop_inspection_and_loan_detail_cells(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    inspections = section(report, "inspections")
    by_equipment = inspections["by_equipment"]
    assert isinstance(by_equipment, dict)
    pasteuriser = by_equipment["eq-pasteuriser"]
    assert pasteuriser["verified_inspections"] == 1
    assert pasteuriser["latest_code"] == "insp2"
    assert pasteuriser["latest_on"] == "2026-06-03"
    assert pasteuriser["next_due_on"] == "2026-12-03"
    assert pasteuriser["defect_count"] == 0
    vat = by_equipment["eq-vat"]
    assert vat["latest_on"] == "2026-06-02"
    assert vat["inspection_overdue"] is False
    press = by_equipment["eq-press"]
    assert press["latest_code"] == "insp3"
    assert press["latest_on"] == "2026-06-04"
    assert press["next_due_on"] == "2026-06-20"
    boiler = by_equipment["eq-boiler"]
    assert boiler["latest_code"] is None
    assert boiler["inspection_overdue"] is False
    loans = section(report, "loans")
    by_borrower = loans["by_borrower"]
    assert isinstance(by_borrower, dict)
    assert by_borrower["Mia"]["loans"] == 2
    assert by_borrower["Tom"]["tools"] == ["torque wrench"]
    assert by_borrower["Sam"]["overdue_out"] == []


def test_workshop_priority_and_borrower_detail(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    equipment = section(report, "equipment")
    by_priority = equipment.get("by_priority")
    assert by_priority is None
    priority = equipment["work_orders_by_priority"]
    assert isinstance(priority, dict)
    assert priority["urgent"]["by_status"] == {"cancelled": 1, "in_progress": 1}
    assert priority["high"]["by_status"] == {"done": 1}
    assert priority["high"]["equipment"] == ["eq-vat"]
    assert priority["normal"]["by_status"] == {"open": 1}
    assert priority["normal"]["equipment"] == ["eq-press"]
    assert priority["low"]["by_status"] == {"done": 1}
    assert priority["low"]["equipment"] == ["eq-vat"]
    assert priority["low"]["completion_bp"] == 10000
    parts = section(report, "parts")
    assert parts["stock_units"] == 10
    assert parts["issued_units"] == 8
    assert parts["returned_units"] == 1
    assert parts["received_units"] == 8
    inspections = section(report, "inspections")
    assert inspections["verified_in_period"] == 4
    assert inspections["defect_count"] == 5
    loans = section(report, "loans")
    assert loans["out_at_period_end"] == ["loan2", "loan4"]
    assert loans["lost_codes"] == ["loan3"]
    cycle = section(report, "cycle")
    assert cycle["work_orders_opened"] == 5
    assert cycle["stock_value_cents"] == 9000
    assert cycle["inspection_cover_bp"] == 5000
    previous = section(report, "previous")
    assert previous["work_orders_done"] == 1
    assert previous["maintenance_due"] == 1
    assert previous["part_receipts"] == 1
    assert previous["tool_loans"] == 1
    gaps = section(report, "gaps")
    assert gaps["tool_value_cents"] is None
    assert gaps["contractor_cost_cents"] is None
    basis = section(report, "basis")
    assert "issued units still issued" in str(basis["parts"])
    assert "loaned on/before period end" in str(basis["loans"])
    assert "completion days opened to completed" in str(basis["work_orders"])
    assert "done lateness against due date" in str(basis["maintenance"])
    assert "stock value at part unit cost" in str(basis["parts"])
    assert "overdue by due date" in str(basis["loans"])
    assert "contractor cost" in str(basis["gaps"])
    assert "downtime" in str(basis["gaps"])
    assert "tool value" in str(basis["gaps"])
    assert "previous period" in str(basis["previous"])
    assert "period" in str(basis["cohort"])
    assert "non-retired equipment" in str(basis["equipment"])
    assert "open overdue by due date" in str(basis["work_orders"])
    assert "cost on done tasks" in str(basis["maintenance"])
    assert "recorded" in str(basis["parts"])
    assert "unsafe state" in str(basis["inspections"])
    assert "still out" in str(basis["loans"])
    assert "derived the same way" in str(basis["previous"])
    assert "None" in str(basis["gaps"])
    assert report["period"] == "2026-06"
