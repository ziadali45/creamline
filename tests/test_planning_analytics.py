"""Capacity forecast: plan vs make, MAPE/bias, vat load, shortage risk."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore
from test_operations_plant import seed_downtime, seed_plant
from test_packaging import seed_lot
from test_planning import seed_allocation, seed_confirmed, seed_plan
from test_planning_depth import seed_forecast, seed_ingredient, seed_reservation
from test_vats import seed_batch, seed_completed_batch

from creamline.domain_planning_analytics import capacity_forecast_report


def _scenario(seeded: SeedStore) -> dict[str, object]:
    seed_confirmed(seeded)  # vat-1 2,000,000ml; cheddar plan week 06-08, 40 wheels, 4M ml
    seeded.make("cheese_vat", "vat-2", name="Vat 2", capacity_ml=1_000_000)
    seed_allocation(seeded, "alloc-1")  # 1.5M ml on 06-09
    seed_allocation(seeded, "alloc-2", planned_on="2026-06-10", milk_ml=1_000_000)
    seeded.move("plan_allocation", "alloc-2", "made")
    seed_plan(
        seeded,
        "plan-brie",
        week_start="2026-06-15",
        style="brie",
        target_wheels=10,
        milk_budget_ml=1_000_000,
    )
    seeded.move("production_plan", "plan-brie", "confirmed")
    seed_allocation(
        seeded,
        "alloc-3",
        plan="plan-brie",
        vat="vat-2",
        planned_on="2026-06-16",
        milk_ml=800_000,
    )
    seed_plan(
        seeded,
        "plan-draft",
        week_start="2026-06-22",
        style="gouda",
        target_wheels=5,
        milk_budget_ml=500_000,
    )
    seed_completed_batch(
        seeded,
        "batch-1",
        started_on="2026-06-09",
        milk_volume_ml=1_800_000,
        actual_cheese_grams=180_000,
    )
    seed_completed_batch(
        seeded,
        "batch-2",
        started_on="2026-06-16",
        milk_volume_ml=1_200_000,
        actual_cheese_grams=132_000,
    )
    seed_completed_batch(
        seeded,
        "batch-3",
        cheese_style="brie",
        started_on="2026-06-17",
        milk_volume_ml=700_000,
        actual_cheese_grams=70_000,
    )
    seed_batch(seeded, "batch-4", started_on="2026-06-23", milk_volume_ml=900_000)
    seeded.move("vat_batch", "batch-4", "filling")
    seed_lot(
        seeded,
        "lot-cheddar",
        product_name="cheddar",
        units=36,
        packed_on="2026-06-20",
        expires_on="2026-09-18",
    )
    seed_lot(
        seeded,
        "lot-brie",
        product_name="brie",
        units=12,
        packed_on="2026-06-21",
        expires_on="2026-09-19",
        unit_weight_grams=250,
    )
    seed_forecast(seeded, "fc-cheddar", style="cheddar", period="2026-06", forecast_units=40)
    seeded.move("demand_forecast", "fc-cheddar", "published", actor=ADMIN)
    seed_forecast(seeded, "fc-brie", style="brie", period="2026-06", forecast_units=10)
    seeded.move("demand_forecast", "fc-brie", "published", actor=ADMIN)
    seed_forecast(seeded, "fc-gouda", style="gouda", period="2026-06", forecast_units=7)
    seed_reservation(seeded, "res-1")  # vat-1, 06-16, 1.5M ml production
    seed_reservation(
        seeded,
        "res-2",
        vat="vat-2",
        reserved_on="2026-06-18",
        milk_ml=500_000,
        purpose="cleaning",
        style="brie",
    )
    seed_ingredient(seeded)  # mesophilic culture 500g required, 320g available, 06-09
    seed_ingredient(
        seeded,
        "ing-2",
        ingredient="rennet",
        required_grams=200,
        available_grams=200,
        needed_on="2026-06-10",
    )
    seed_ingredient(
        seeded,
        "ing-3",
        ingredient="salt",
        required_grams=5_000,
        available_grams=1_000,
        needed_on="2026-06-12",
    )
    seeded.make(
        "starter_culture",
        "cult-exp",
        name="Mesophilic culture DVS",
        received_on="2026-06-01",
        expires_on="2026-06-08",
        doses=5,
    )
    seeded.make(
        "rennet_lot",
        "rennet-1",
        name="Rennet extract",
        received_on="2026-06-01",
        expires_on="2026-06-20",
        remaining_ml=4_000,
    )
    seed_plant(seeded)  # equipment past-1
    seeded.make("equipment", "press-1", name="Press 1", kind="press")
    seeded.make("equipment", "boiler-1", name="Boiler 1", kind="boiler")
    seed_downtime(seeded)  # past-1 breakdown from 06-10 22:00
    seeded.update("equipment_downtime", "down-1", ended_on="2026-06-11", ended_at="01:00")
    seeded.move("equipment_downtime", "down-1", "closed")
    seed_downtime(
        seeded,
        "down-2",
        equipment="press-1",
        started_on="2026-06-12",
        started_at="06:00",
        ended_on="2026-06-12",
        ended_at="07:00",
        cause="cleaning",
        production_lost_ml=0,
    )
    seeded.move("equipment_downtime", "down-2", "closed")
    seed_downtime(seeded, "down-3", started_on="2026-06-20", started_at="09:00")
    seeded.make(
        "vat_turnaround",
        "turn-1",
        vat="vat-1",
        batch="batch-1",
        drained_on="2026-06-09",
        cleaned_on="2026-06-10",
        downtime_minutes=90,
        cleaning="cip",
    )
    seeded.make(
        "vat_turnaround",
        "turn-2",
        vat="vat-1",
        batch="batch-2",
        drained_on="2026-06-16",
        cleaned_on="2026-06-17",
        downtime_minutes=45,
        cleaning="manual",
    )
    return capacity_forecast_report(seeded, "2026-06")


def _style(report: dict[str, object], style: str) -> dict[str, object]:
    return next(row for row in report["by_style"] if row["style"] == style)  # type: ignore[union-attr]


def test_planned_vs_actual_by_style_and_week(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    assert (report["days"], report["plans"], report["excluded_plans"]) == (30, 2, 1)
    assert report["completed_batches"] == 3
    cheddar = _style(report, "cheddar")
    assert (cheddar["target_wheels"], cheddar["milk_budget_ml"]) == (40, 4_000_000)
    assert (cheddar["allocated_ml"], cheddar["allocation_bp"]) == (2_500_000, 6250)
    assert (cheddar["completed_batches"], cheddar["actual_milk_ml"]) == (2, 3_000_000)
    assert (cheddar["milk_variance_ml"], cheddar["milk_variance_bp"]) == (-1_000_000, -2500)
    assert cheddar["actual_cheese_grams"] == 312_000
    assert (cheddar["packed_units"], cheddar["packed_vs_target_bp"]) == (36, 9000)
    brie = _style(report, "brie")
    assert (brie["allocated_ml"], brie["allocation_bp"]) == (800_000, 8000)
    assert (brie["actual_milk_ml"], brie["milk_variance_bp"]) == (700_000, -3000)
    assert (brie["packed_units"], brie["packed_vs_target_bp"]) == (12, 12000)
    assert [row["style"] for row in report["by_style"]] == ["brie", "cheddar"]  # type: ignore[union-attr]
    weeks = {row["week_start"]: row for row in report["by_week"]}  # type: ignore[union-attr]
    assert weeks["2026-06-08"]["planned_budget_ml"] == 4_000_000
    assert weeks["2026-06-08"]["actual_milk_ml"] == 1_800_000
    assert weeks["2026-06-08"]["variance_bp"] == -5500
    assert weeks["2026-06-15"]["planned_budget_ml"] == 1_000_000
    assert weeks["2026-06-15"]["actual_milk_ml"] == 1_900_000
    assert weeks["2026-06-15"]["variance_bp"] == 9000


def test_forecast_mape_and_bias(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    forecast = report["forecast"]  # type: ignore[assignment]
    rows = {row["style"]: row for row in forecast["by_style"]}  # type: ignore[index,union-attr]
    assert set(rows) == {"brie", "cheddar"}  # draft gouda forecast excluded
    assert (rows["cheddar"]["error_units"], rows["cheddar"]["bias_bp"]) == (4, 1111)
    assert (rows["brie"]["error_units"], rows["brie"]["bias_bp"]) == (-2, -1667)
    assert rows["brie"]["abs_error_bp"] == 1667
    assert forecast["mape_bp"] == 1389  # type: ignore[index]
    assert forecast["bias_bp"] == 417  # type: ignore[index]
    assert forecast["total_actual_packed_units"] == 48  # type: ignore[index]
    assert forecast["zero_actual_styles"] == []  # type: ignore[index]


def test_vat_load_ingredient_risk_and_bottleneck(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    vats = {row["vat"]: row for row in report["vats"]}  # type: ignore[union-attr]
    # Vat-1 loads three completed batches plus the filling batch-4.
    assert (vats["vat-1"]["batches"], vats["vat-1"]["batch_milk_ml"]) == (4, 4_600_000)
    assert vats["vat-1"]["utilisation_bp"] == 767
    assert vats["vat-1"]["mean_fill_bp"] == 5750
    assert (vats["vat-1"]["reserved_ml"], vats["vat-1"]["reserved_bp"]) == (1_500_000, 250)
    assert (vats["vat-2"]["batches"], vats["vat-2"]["utilisation_bp"]) == (0, 0)
    assert vats["vat-2"]["reserved_bp"] == 167
    assert report["idle_vats"] == ["vat-2"]
    ingredients = report["ingredients"]  # type: ignore[assignment]
    by_name = {row["ingredient"]: row for row in ingredients["by_ingredient"]}  # type: ignore[index,union-attr]
    assert by_name["mesophilic culture"]["shortage_grams"] == 180
    assert by_name["mesophilic culture"]["coverage_bp"] == 6400
    assert by_name["rennet"]["shortage_grams"] == 0
    assert by_name["salt"]["coverage_bp"] == 2000
    assert ingredients["total_shortage_grams"] == 4_180  # type: ignore[index]
    assert [row["requirement"] for row in ingredients["at_risk"]] == ["ing-3", "ing-1"]  # type: ignore[index,union-attr]
    expiring = ingredients["expiring_before_use"]  # type: ignore[index]
    assert [row["lot"] for row in expiring] == ["cult-exp"]  # type: ignore[union-attr]
    assert expiring[0]["needed_on"] == "2026-06-09"  # type: ignore[index]
    bottleneck = report["bottleneck"]  # type: ignore[assignment]
    assert bottleneck["bottleneck_equipment"] == "past-1"  # type: ignore[index]
    equipment = {row["equipment"]: row for row in bottleneck["by_equipment"]}  # type: ignore[index,union-attr]
    assert (equipment["past-1"]["downtime_minutes"], equipment["past-1"]["downtime_bp"]) == (
        180,
        42,
    )
    assert (equipment["press-1"]["downtime_minutes"], equipment["press-1"]["downtime_bp"]) == (
        60,
        14,
    )
    assert bottleneck["open_downtime"] == ["down-3"]  # type: ignore[index]
    assert bottleneck["turnaround_minutes_by_vat"] == {"vat-1": 135}  # type: ignore[index]
    assert bottleneck["equipment_without_downtime"] == 1  # type: ignore[index]


def test_capacity_forecast_cli_empty_store(cli_admin: Cli) -> None:
    report = cli_admin.group("planning").json("capacity-forecast", "2026-06")
    assert report["by_style"] == []
    assert report["forecast"]["mape_bp"] is None
    assert report["bottleneck"]["bottleneck_equipment"] is None
    assert "vat_utilisation" in report["basis"]
