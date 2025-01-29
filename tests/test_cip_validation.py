"""CIP validation: recipes, measured runs, alarms, stock, water reuse."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, QA, Cli, SeedStore, refuses, seeder
from test_operations import seed_equipment

from creamline.domain_cip_reports import (
    alarm_register,
    recipe_register,
    stock_check_report,
    validation_report,
    water_reuse_report,
)
from creamline.domain_cip_validation import validation_failures

seed_recipe = seeder(
    "cip_recipe",
    {
        "circuit": "pasteuriser-circuit",
        "chemical": "caustic",
        "target_concentration_bp": 200,
        "tolerance_bp": 1000,
        "min_temperature_mdeg": 70000,
        "contact_minutes": 20,
    },
    code="recipe-caustic",
)
seed_run = seeder(
    "cip_validation_run",
    {
        "recipe": "recipe-caustic",
        "equipment": "past-1",
        "run_on": "2026-06-02",
        "measured_concentration_bp": 195,
        "measured_temperature_mdeg": 74000,
        "contact_minutes_actual": 24,
        "rinse_ph_centi": 705,
        "passed": 1,
        "operator": "mia",
    },
    code="val-1",
)
seed_alarm = seeder(
    "cip_alarm",
    {
        "equipment": "past-1",
        "raised_on": "2026-06-02",
        "raised_at": "09:15",
        "alarm_type": "low_temperature",
        "severity": "critical",
    },
    code="alarm-1",
)
seed_lot = seeder(
    "cip_chemical_lot",
    {
        "chemical": "caustic",
        "supplier": "ChemCo",
        "received_on": "2026-05-20",
        "quantity_ml": 200_000,
        "concentration_bp": 5000,
        "expires_on": "2026-11-20",
    },
    code="caustic-1",
)
seed_check = seeder(
    "chemical_stock_check",
    {
        "lot": "caustic-1",
        "checked_on": "2026-06-10",
        "counted_ml": 148_000,
        "book_ml": 150_000,
        "variance_ml": -2000,
        "counter": "mia",
    },
    code="check-1",
)
seed_reuse = seeder(
    "rinse_water_reuse",
    {
        "equipment": "past-1",
        "recorded_on": "2026-06-02",
        "recovered_ml": 900_000,
        "reused_ml": 700_000,
        "discharged_ml": 150_000,
        "turbidity_ntu": 12,
    },
    code="reuse-1",
)


def _active_recipe(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    seed_recipe(seeded)
    seeded.transition("cip_recipe", "recipe-caustic", "approved", ADMIN)
    seeded.transition("cip_recipe", "recipe-caustic", "active", MAKER)


def test_recipe_approval_and_single_active(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    with refuses("cip_recipe_ph_band_inverted"):
        seed_recipe(seeded, "recipe-bad", rinse_ph_min_centi=800, rinse_ph_max_centi=700)
    seed_recipe(seeded)
    with refuses("segregation_of_duties"):
        seeded.transition("cip_recipe", "recipe-caustic", "approved", MAKER)
    seeded.transition("cip_recipe", "recipe-caustic", "approved", ADMIN)
    seeded.transition("cip_recipe", "recipe-caustic", "active", MAKER)
    seed_recipe(seeded, "recipe-v2", target_concentration_bp=220)
    seeded.transition("cip_recipe", "recipe-v2", "approved", ADMIN)
    with refuses("cip_recipe_already_active"):
        seeded.transition("cip_recipe", "recipe-v2", "active", MAKER)
    seeded.transition("cip_recipe", "recipe-caustic", "superseded", QA)
    seeded.transition("cip_recipe", "recipe-v2", "active", MAKER)
    register = recipe_register(seeded, date(2026, 6, 10))
    assert register["active_recipes"] == 1
    assert register["unvalidated"] == ["recipe-v2"]


def test_validation_verdict_matches_recipe_bands(seeded: SeedStore) -> None:
    _active_recipe(seeded)
    seed_run(seeded)
    recipe = seeded.get("cip_recipe", "recipe-caustic")
    weak = {
        "measured_concentration_bp": 150,
        "measured_temperature_mdeg": 64000,
        "contact_minutes_actual": 12,
        "rinse_ph_centi": 910,
    }
    failures = validation_failures(recipe, weak)
    assert len(failures) == 4
    with refuses("cip_validation_verdict_mismatch"):
        seed_run(seeded, "val-lie", **weak, passed=1)
    seed_run(seeded, "val-weak", run_on="2026-06-03", **weak, passed=0)
    seed_run(seeded, "val-2", run_on="2026-06-04", measured_concentration_bp=218)
    seeded.transition("cip_validation_run", "val-1", "verified", QA)
    report = validation_report(seeded, "2026-06")
    assert report["runs"] == 3
    assert report["passed"] == 2
    assert report["pass_rate_bp"] == 6667
    assert report["verified"] == 1
    cell = report["by_circuit"]["pasteuriser-circuit"]
    assert cell["pass_rate_bp"] == 6667
    assert len(report["failed_runs"][0]["failures"]) == 4
    register = recipe_register(seeded, date(2026, 6, 10))
    assert register["latest_failed"] == []
    assert register["recipes"][0]["latest_validation"]["code"] == "val-2"


def test_validation_refuses_unapproved_recipe(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    seed_recipe(seeded)
    with refuses("cip_recipe_not_approved"):
        seed_run(seeded)


def test_critical_alarm_must_be_owned_before_clearing(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    with refuses("cip_alarm_time_shape"):
        seed_alarm(seeded, "alarm-time", raised_at="9am")
    seed_alarm(seeded)
    seeded.update(
        "cip_alarm",
        "alarm-1",
        {"action_taken": "steam trap replaced", "cleared_on": "2026-06-02"},
        MAKER,
    )
    with refuses("cip_alarm_critical_unacknowledged"):
        seeded.transition("cip_alarm", "alarm-1", "cleared", MAKER)
    seeded.transition("cip_alarm", "alarm-1", "acknowledged", QA)
    cleared = seeded.transition("cip_alarm", "alarm-1", "cleared", MAKER)
    assert cleared["status"] == "cleared"
    seed_alarm(seeded, "alarm-2", raised_on="2026-06-05", alarm_type="rinse_ph", severity="major")
    register = alarm_register(seeded, date(2026, 6, 9))
    assert register["open_count"] == 1
    assert register["critical_open"] == 0
    assert register["oldest_open_age_days"] == 4
    assert register["by_type"] == {"low_temperature": 1, "rinse_ph": 1}
    assert register["alarms"][0]["equipment_name"] == "Pasteuriser 1"


def test_chemical_stock_variance_and_shortage(seeded: SeedStore) -> None:
    seed_lot(seeded)
    with refuses("chemical_stock_variance_mismatch"):
        seed_check(seeded, "check-bad", variance_ml=-1000)
    with refuses("chemical_stock_count_exceeds_lot"):
        seed_check(seeded, "check-over", counted_ml=210_000, book_ml=210_000, variance_ml=0)
    seed_check(seeded)
    reconciled = seeded.transition("chemical_stock_check", "check-1", "reconciled", QA)
    assert reconciled["status"] == "reconciled"
    seed_check(
        seeded,
        "check-short",
        checked_on="2026-06-20",
        counted_ml=120_000,
        book_ml=140_000,
        variance_ml=-20_000,
    )
    with refuses("chemical_stock_shortage_uninvestigated"):
        seeded.transition("chemical_stock_check", "check-short", "reconciled", QA)
    seeded.transition("chemical_stock_check", "check-short", "investigated", MAKER)
    report = stock_check_report(seeded, "2026-06")
    assert report["total_variance_ml"] == -22_000
    assert report["shortage_ml"] == 22_000
    assert report["investigating"] == 1
    assert report["unreconciled"] == 1
    short = next(row for row in report["checks"] if row["code"] == "check-short")
    assert short["variance_bp"] == -1429
    assert short["chemical"] == "caustic"


def test_rinse_water_accounting_and_turbidity(seeded: SeedStore) -> None:
    seed_equipment(seeded)
    with refuses("rinse_reuse_exceeds_recovered"):
        seed_reuse(seeded, "reuse-over", reused_ml=800_000, discharged_ml=200_000)
    with refuses("rinse_reuse_too_turbid"):
        seed_reuse(seeded, "reuse-cloudy", turbidity_ntu=90)
    seed_reuse(seeded)
    seed_reuse(
        seeded,
        "reuse-2",
        recorded_on="2026-06-03",
        recovered_ml=600_000,
        reused_ml=600_000,
        discharged_ml=0,
    )
    report = water_reuse_report(seeded, "2026-06")
    assert report["recovered_ml"] == 1_500_000
    assert report["reused_ml"] == 1_300_000
    assert report["reuse_bp"] == 8667
    assert report["unaccounted_ml"] == 50_000
    assert report["by_equipment"][0]["equipment"] == "past-1"
    assert report["by_equipment"][0]["unaccounted_ml"] == 50_000


def test_cip_validation_commands_through_cli(cli: Cli) -> None:
    cli.add_actor()
    cli.add("operations", "equipment", "past-1", name="Pasteuriser 1", kind="pasteuriser")
    cli.add(
        "operations",
        "cip-recipe",
        "recipe-caustic",
        circuit="pasteuriser-circuit",
        chemical="caustic",
        target_concentration_bp=200,
        min_temperature_mdeg=70000,
        contact_minutes=20,
    )
    cli.ok("operations", "cip-recipe", "transition", "recipe-caustic", "approved")
    cli.ok("operations", "cip-recipe", "transition", "recipe-caustic", "active")
    cli.add(
        "operations",
        "cip-validation-run",
        "val-1",
        recipe="recipe-caustic",
        equipment="past-1",
        run_on="2026-06-02",
        measured_concentration_bp=195,
        measured_temperature_mdeg=74000,
        contact_minutes_actual=24,
        rinse_ph_centi=705,
        passed=1,
        operator="mia",
    )
    report = cli.json("operations", "cip-validation", "2026-06")
    assert report["pass_rate_bp"] == 10000
    alarms = cli.json("operations", "cip-alarms")
    assert alarms["open_count"] == 0
    checks = cli.json("operations", "chemical-stock-checks", "2026-06")
    assert checks["total_variance_ml"] == 0
    reuse = cli.json("operations", "water-reuse", "2026-06")
    assert reuse["recovered_ml"] == 0
    recipes = cli.json("operations", "cip-recipes")
    assert recipes["active_recipes"] == 1
    assert recipes["unvalidated"] == []
