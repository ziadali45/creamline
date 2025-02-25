"""Workshop area: stock-bound part issues and work orders."""

from __future__ import annotations

from datetime import date

from conftest import (
    Cli,
    SeedStore,
    add_equipment,
    ensure_equipment,
    refuses,
    seed_equipment,
    seeder,
)

from creamline.domain_workshop import reorder_report, workshop_summary

seed_part = seeder(
    "spare_part",
    {
        "name": "Plate gasket",
        "equipment": "past-1",
        "stock_count": 6,
        "reorder_level": 4,
        "unit_cost_cents": 1250,
    },
    code="gasket-1",
    needs=(ensure_equipment,),
)

seed_order = seeder(
    "work_order",
    {
        "equipment": "past-1",
        "title": "Replace plate gaskets",
        "priority": "high",
        "opened_on": "2026-06-08",
        "due_on": "2026-06-12",
    },
    code="wo-1",
    needs=(ensure_equipment,),
)

seed_issue = seeder(
    "part_issue", {"work_order": "wo-1", "part": "gasket-1", "units": 4, "issued_on": "2026-06-09"}
)


def test_part_issue_moves_stock_and_refuses_beyond(seeded: SeedStore) -> None:
    seed_part(seeded)
    seed_order(seeded)
    seed_issue(seeded, "issue-1")
    assert seeded.get("spare_part", "gasket-1")["stock_count"] == 2
    with refuses("insufficient_stock"):
        seed_issue(seeded, "issue-2", units=3)
    assert [row["code"] for row in reorder_report(seeded)] == ["gasket-1"]
    seeded.move("part_issue", "issue-1", "returned")
    assert seeded.get("spare_part", "gasket-1")["stock_count"] == 6
    assert reorder_report(seeded) == []


def test_work_order_lifecycle_and_closed_issue_refusal(seeded: SeedStore) -> None:
    seed_part(seeded)
    with refuses("work_order_window"):
        seed_order(seeded, due_on="2026-06-01")
    seed_order(seeded)
    seeded.move("work_order", "wo-1", "in_progress")
    seeded.move("work_order", "wo-1", "done")
    order = seeded.get("work_order", "wo-1")
    assert order["completed_on"] == date.today().isoformat()
    assert seeded.get("equipment", "past-1")["last_serviced_on"] == (date.today().isoformat())
    with refuses("work_order_closed"):
        seed_issue(seeded, "issue-1", units=1)
    summary = workshop_summary(seeded, date(2026, 6, 20))
    assert summary["overdue_work_orders"] == 0
    assert summary["stock_value_cents"] == 6 * 1250


def test_retired_equipment_refuses_work_orders(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    seeded.move("equipment", "past-1", "retired")
    with refuses("equipment_retired"):
        seed_order(seeded)


def test_workshop_cli(cli_admin: Cli) -> None:
    workshop_cli = cli_admin.group("workshop")
    add_equipment(cli_admin)
    workshop_cli.add(
        "spare-part",
        "gasket-1",
        name="Plate gasket",
        equipment="past-1",
        stock_count=2,
        reorder_level=4,
        unit_cost_cents=1250,
    )
    reorder = workshop_cli.json("reorder")
    assert reorder["count"] == 1
    assert reorder["reorder_cost_cents"] == 2 * 1250
    summary = workshop_cli.json("summary")
    assert summary["stock_value_cents"] == 2500
    assert summary["parts_to_reorder"] == 1
