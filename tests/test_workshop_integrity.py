"""Workshop integrity: equipment, work orders, and maintenance."""

from __future__ import annotations

from conftest import ADMIN, QA, SeedStore, section

from creamline.domain_workshop_integrity import workshop_integrity_report


def _cell(parent: dict[str, object], name: str) -> dict[str, object]:
    found = parent[name]
    assert isinstance(found, dict)
    return found


def _dist(value: object) -> tuple[object, ...]:
    assert isinstance(value, dict)
    return tuple(value[key] for key in ("count", "total", "mean", "median", "min", "max"))


def _workshop_scenario(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    equipment = (
        (
            "eq-pasteuriser",
            "Pasteuriser",
            "pasteuriser",
            "dairy",
            "2024-01-01",
            90,
            "2026-04-01",
            "active",
        ),
        ("eq-vat", "Vat One", "vat", "vat room", "2024-02-01", 30, "2026-05-15", "active"),
        (
            "eq-press",
            "Press One",
            "press",
            "press room",
            "2024-03-01",
            60,
            "2026-06-01",
            "maintenance",
        ),
        ("eq-boiler", "Boiler", "boiler", "plant room", "2024-04-01", 90, None, "active"),
        (
            "eq-old",
            "Old Fridge",
            "refrigeration",
            "store",
            "2020-01-01",
            90,
            "2026-01-01",
            "retired",
        ),
    )
    for code, name, kind, location, installed, interval, serviced, status in equipment:
        make("equipment", code, name=name, kind=kind, location=location,
             installed_on=installed, service_interval_days=interval,
             last_serviced_on=serviced)  # fmt: skip
        if status != "active":
            move("equipment", code, status, actor=ADMIN)
    parts = (
        ("part-seal", "Vat seal", "eq-vat", 6, 5, 1000, "active"),
        ("part-valve", "Steam valve", "eq-pasteuriser", 3, 5, 2000, "active"),
        ("part-belt", "Press belt", "eq-press", 0, 2, 1500, "active"),
        ("part-filter", "Boiler filter", "eq-boiler", 0, 1, 500, "active"),
        ("part-old", "Old gasket", "eq-old", 4, 1, 100, "obsolete"),
    )
    for code, name, item, stock, reorder, cost, status in parts:
        make("spare_part", code, name=name, equipment=item, stock_count=stock,
             reorder_level=reorder, unit_cost_cents=cost)  # fmt: skip
        if status == "obsolete":
            move("spare_part", code, "obsolete", actor=ADMIN)
    orders = (
        (
            "wo0",
            "eq-press",
            "Adjust press",
            "normal",
            "2026-05-10",
            "2026-05-20",
            "2026-05-12",
            "done",
        ),
        (
            "wo1",
            "eq-vat",
            "Replace vat seal",
            "high",
            "2026-06-02",
            "2026-06-05",
            "2026-06-04",
            "done",
        ),
        (
            "wo2",
            "eq-pasteuriser",
            "Fix steam valve",
            "urgent",
            "2026-06-03",
            "2026-06-20",
            None,
            "in_progress",
        ),
        (
            "wo3",
            "eq-press",
            "Inspect press belt",
            "normal",
            "2026-06-05",
            "2026-07-05",
            None,
            "open",
        ),
        (
            "wo4",
            "eq-boiler",
            "Boiler alarm",
            "urgent",
            "2026-06-06",
            "2026-06-10",
            None,
            "cancelled",
        ),
        ("wo5", "eq-vat", "Polish vat", "low", "2026-06-07", "2026-06-30", "2026-06-09", "done"),
    )
    for code, item, title, priority, opened, due, _completed, _status in orders:
        make("work_order", code, equipment=item, title=title, priority=priority,
             opened_on=opened, due_on=due)  # fmt: skip
    receipts = (
        ("rec0", "part-belt", 2, "2026-05-09", 1400, "PartsCo", "recorded"),
        ("rec1", "part-filter", 5, "2026-06-04", 450, "PartsCo", "recorded"),
        ("rec2", "part-seal", 3, "2026-06-08", 1100, "PartsCo", "recorded"),
        ("rec3", "part-valve", 2, "2026-06-09", 2100, "SealSupply", "void"),
    )
    for code, part, units, received_on, cost, supplier, status in receipts:
        make("part_receipt", code, part=part, units=units, received_on=received_on,
             unit_cost_cents=cost, supplier_name=supplier)  # fmt: skip
        if status == "void":
            move("part_receipt", code, "void", actor=QA)
    issues = (
        ("iss0", "wo0", "part-belt", 1, "2026-05-11", "issued"),
        ("iss1", "wo1", "part-seal", 4, "2026-06-02", "issued"),
        ("iss2", "wo2", "part-valve", 2, "2026-06-03", "issued"),
        ("iss3", "wo3", "part-belt", 1, "2026-06-05", "returned"),
        ("iss4", "wo5", "part-seal", 2, "2026-06-07", "issued"),
    )
    for code, order, part, units, issued_on, status in issues:
        make("part_issue", code, work_order=order, part=part, units=units, issued_on=issued_on)
        if status == "returned":
            move("part_issue", code, "returned", actor=QA)
    serviced = {"eq-pasteuriser": "2026-04-01", "eq-vat": "2026-05-15", "eq-press": "2026-06-01"}
    for code, _item, _title, _priority, _opened, _due, completed, status in orders:
        if status == "in_progress":
            move("work_order", code, "in_progress")
        if status == "done":
            move("work_order", code, "done", actor=QA)
            seeded.update("work_order", code, completed_on=completed)
        if status == "cancelled":
            move("work_order", code, "cancelled", actor=QA)
    for code, serviced_on in serviced.items():
        seeded.update("equipment", code, last_serviced_on=serviced_on)
    maintenance = (
        ("mt0", "eq-press", "inspect", "2026-05-15", 0, "2026-05-15", 3000, "done"),
        ("mt1", "eq-vat", "repair", "2026-06-03", 30, "2026-06-05", 10000, "done"),
        ("mt2", "eq-pasteuriser", "calibrate", "2026-06-10", 90, "2026-06-09", 5000, "done"),
        ("mt3", "eq-press", "lubricate", "2026-06-15", 30, None, 0, "pending"),
        ("mt4", "eq-boiler", "inspect", "2026-06-30", 90, None, 0, "pending"),
        ("mt5", "eq-vat", "replace", "2026-06-20", 0, None, 0, "skipped"),
    )
    for code, item, task_type, due_on, interval, done_on, cost, status in maintenance:
        make("maintenance_task", code, equipment=item, task_type=task_type, due_on=due_on,
             interval_days=0 if status == "done" else interval, done_on=done_on,
             cost_cents=cost)  # fmt: skip
        if status != "pending":
            move("maintenance_task", code, status, actor=QA)
        if status == "done" and interval:
            seeded.update("maintenance_task", code, interval_days=interval)
    for code, serviced_on in serviced.items():
        seeded.update("equipment", code, last_serviced_on=serviced_on)
    inspections = (
        ("insp0", "eq-vat", "2026-05-02", "2026-06-02", "safety", "pass", 0, None, "verified"),
        (
            "insp1",
            "eq-vat",
            "2026-06-02",
            "2026-07-02",
            "safety",
            "defects_found",
            2,
            "seal worn",
            "verified",
        ),
        (
            "insp2",
            "eq-pasteuriser",
            "2026-06-03",
            "2026-12-03",
            "safety",
            "pass",
            0,
            None,
            "verified",
        ),
        (
            "insp3",
            "eq-press",
            "2026-06-04",
            "2026-06-20",
            "safety",
            "unsafe",
            3,
            "guard missing",
            "verified",
        ),
        ("insp4", "eq-boiler", "2026-06-05", "2026-12-05", "safety", "pass", 0, None, "recorded"),
        ("insp5", "eq-old", "2026-06-06", "2026-12-06", "safety", "pass", 0, None, "verified"),
    )
    for code, item, inspected, next_due, checklist, result, defects, notes, status in inspections:
        make("equipment_inspection", code, equipment=item, inspected_on=inspected,
             next_due_on=next_due, checklist=checklist, result=result,
             defect_count=defects, notes=notes)  # fmt: skip
        if status == "verified":
            move("equipment_inspection", code, "verified", actor=QA)
    loans = (
        ("loan0", "hammer", "Mia", "2026-05-10", "2026-05-17", "returned"),
        ("loan1", "wrench", "Mia", "2026-06-02", "2026-06-09", "returned"),
        ("loan2", "torque wrench", "Tom", "2026-06-03", "2026-06-10", "loaned"),
        ("loan3", "drill", "Mia", "2026-06-05", "2026-06-12", "lost"),
        ("loan4", "ladder", "Sam", "2026-06-20", "2026-07-05", "loaned"),
    )
    for code, tool, borrower, loaned_on, due_on, status in loans:
        make("tool_loan", code, tool_name=tool, borrower=borrower,
             loaned_on=loaned_on, due_on=due_on)  # fmt: skip
        if status != "loaned":
            move("tool_loan", code, status, actor=QA)


def test_workshop_equipment_and_work_order_agreement(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    report = workshop_integrity_report(seeded, "2026-06")
    equipment = section(report, "equipment")
    assert report["period"] == "2026-06"
    assert equipment["equipment"] == 5
    assert equipment["equipment_by_status"] == {"active": 3, "maintenance": 1, "retired": 1}
    assert equipment["equipment_by_kind"] == {
        "boiler": 1,
        "pasteuriser": 1,
        "press": 1,
        "refrigeration": 1,
        "vat": 1,
    }
    assert equipment["service_overdue"] == ["eq-vat"]
    assert equipment["work_orders_opened"] == 5
    assert equipment["work_orders_by_status"] == {
        "cancelled": 1,
        "done": 2,
        "in_progress": 1,
        "open": 1,
    }
    assert equipment["completion_bp"] == 4000
    assert _dist(equipment["completion_days"]) == (2, 4, 2, 2, 2, 2)
    assert equipment["open_at_period_end"] == ["wo2", "wo3"]
    assert equipment["overdue_open"] == ["wo2"]
    assert equipment["urgent_open"] == ["wo2"]
    by_priority = _cell(equipment, "work_orders_by_priority")
    urgent = _cell(by_priority, "urgent")
    assert urgent["opened"] == 2
    assert urgent["done"] == 0
    assert urgent["completion_bp"] == 0
    assert urgent["equipment"] == ["eq-boiler", "eq-pasteuriser"]
    assert _cell(by_priority, "high")["completion_bp"] == 10000
    assert _cell(by_priority, "low")["done"] == 1
    assert _cell(by_priority, "normal")["opened"] == 1
    by_equipment = _cell(equipment, "by_equipment")
    vat = _cell(by_equipment, "eq-vat")
    assert vat["service_due_on"] == "2026-06-14"
    assert vat["service_overdue"] is True
    assert vat["work_orders_opened"] == 2
    assert vat["work_orders_by_status"] == {"done": 2}
    assert vat["maintenance_due"] == 2
    pasteuriser = _cell(by_equipment, "eq-pasteuriser")
    assert pasteuriser["service_due_on"] == "2026-06-30"
    assert pasteuriser["service_overdue"] is False
    boiler = _cell(by_equipment, "eq-boiler")
    assert boiler["service_due_on"] is None
    assert boiler["maintenance_due"] == 1
    old = _cell(by_equipment, "eq-old")
    assert old["service_overdue"] is False
    assert old["work_orders_opened"] == 0
