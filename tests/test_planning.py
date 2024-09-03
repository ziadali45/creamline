"""Planning area: budget-bound allocations inside the plan week."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses, seeder

from creamline.domain_planning import allocated_ml, plan_position

seed_plan = seeder(
    "production_plan",
    {
        "week_start": "2026-06-08",
        "style": "cheddar",
        "target_wheels": 40,
        "milk_budget_ml": 4_000_000,
    },
    code="plan-w24",
)

seed_allocation = seeder(
    "plan_allocation",
    {"plan": "plan-w24", "vat": "vat-1", "planned_on": "2026-06-09", "milk_ml": 1_500_000},
)


def seed_confirmed(seeded: SeedStore) -> None:
    seeded.make("cheese_vat", "vat-1", name="Vat 1", capacity_ml=2_000_000)
    seed_plan(seeded)
    seeded.move("production_plan", "plan-w24", "confirmed")


def test_allocations_need_confirmed_plan_and_week(seeded: SeedStore) -> None:
    seeded.make("cheese_vat", "vat-1", name="Vat 1", capacity_ml=2_000_000)
    seed_plan(seeded)
    with refuses("plan_not_confirmed"):
        seed_allocation(seeded, "alloc-1")
    seeded.move("production_plan", "plan-w24", "confirmed")
    with refuses("allocation_outside_week"):
        seed_allocation(seeded, "alloc-1", planned_on="2026-06-15")
    seed_allocation(seeded, "alloc-1", planned_on="2026-06-14")  # Sunday, in week


def test_budget_and_vat_capacity_bind(seeded: SeedStore) -> None:
    seed_confirmed(seeded)
    with refuses("allocation_exceeds_vat"):
        seed_allocation(seeded, "alloc-big", milk_ml=2_000_001)
    seed_allocation(seeded, "alloc-1")
    seed_allocation(seeded, "alloc-2", planned_on="2026-06-10")
    with refuses("plan_budget_exceeded"):
        seed_allocation(seeded, "alloc-3", planned_on="2026-06-11", milk_ml=1_000_001)
    seed_allocation(seeded, "alloc-3", planned_on="2026-06-11", milk_ml=1_000_000)
    assert allocated_ml(seeded, "plan-w24") == 4_000_000
    seeded.move("plan_allocation", "alloc-3", "cancelled")
    position = plan_position(seeded, "plan-w24")
    assert position["remaining_ml"] == 1_000_000
    assert [row["code"] for row in position["allocations"]] == ["alloc-1", "alloc-2"]  # type: ignore[union-attr]


def test_planning_cli(cli_admin: Cli) -> None:
    cli_admin.add("vats", "cheese-vat", "vat-1", name="Vat 1", capacity_ml=2_000_000)
    cli_admin.add(
        "planning",
        "production-plan",
        "plan-w24",
        week_start="2026-06-08",
        style="cheddar",
        target_wheels=40,
        milk_budget_ml=4_000_000,
    )
    cli_admin.run("planning", "production-plan", "transition", "plan-w24", "confirmed")
    cli_admin.add(
        "planning",
        "plan-allocation",
        "alloc-1",
        plan="plan-w24",
        vat="vat-1",
        planned_on="2026-06-09",
        milk_ml=1_500_000,
    )
    position = cli_admin.json("planning", "position", "plan-w24")
    assert position["allocated_ml"] == 1_500_000
    assert position["remaining_ml"] == 2_500_000
    summary = cli_admin.json("planning", "summary")
    assert summary["confirmed_budget_ml"] == 4_000_000
    assert summary["target_wheels"] == 40
