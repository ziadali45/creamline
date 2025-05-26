"""CIP analytics: validation trend and chemical efficiency exact figures."""

from __future__ import annotations

from conftest import ADMIN, MAKER, QA, Cli, SeedStore, make
from test_cip_validation import seed_alarm, seed_check, seed_lot, seed_recipe, seed_reuse, seed_run
from test_operations_plant import seed_dose, seed_plant

from creamline.domain_cip_analytics import chemical_efficiency_report, validation_trend_report


def _activate(seeded: SeedStore, code: str) -> None:
    seeded.transition("cip_recipe", code, "approved", ADMIN)
    seeded.transition("cip_recipe", code, "active", MAKER)


def _recipes(seeded: SeedStore) -> None:
    seed_recipe(seeded)
    seed_recipe(
        seeded,
        "recipe-acid",
        circuit="vat-circuit",
        chemical="acid",
        target_concentration_bp=300,
        min_temperature_mdeg=65000,
        contact_minutes=15,
    )
    seed_recipe(seeded, "recipe-sanitiser", circuit="filler-circuit", chemical="sanitiser")
    for code in ("recipe-caustic", "recipe-acid", "recipe-sanitiser"):
        _activate(seeded, code)
    make(seeded, "equipment", "vat-1", name="Vat 1", kind="vat")


def test_validation_trend_pass_modes_streaks_and_stale_recipes(seeded: SeedStore) -> None:
    _recipes(seeded)
    seed_run(
        seeded,
        "val-may",
        run_on="2026-05-20",
        measured_concentration_bp=200,
        measured_temperature_mdeg=70000,
    )
    seed_run(seeded)
    seed_run(seeded, "val-2", run_on="2026-06-03", measured_concentration_bp=150, passed=0)
    seed_run(
        seeded,
        "val-3",
        run_on="2026-06-04",
        measured_concentration_bp=200,
        measured_temperature_mdeg=64000,
        passed=0,
    )
    seed_run(
        seeded,
        "val-4",
        run_on="2026-06-05",
        measured_concentration_bp=150,
        measured_temperature_mdeg=64000,
        contact_minutes_actual=12,
        rinse_ph_centi=910,
        passed=0,
    )
    acid = {"recipe": "recipe-acid", "equipment": "vat-1", "contact_minutes_actual": 15}
    seed_run(
        seeded,
        "val-5",
        run_on="2026-06-06",
        measured_concentration_bp=310,
        measured_temperature_mdeg=66000,
        **acid,
    )
    seed_run(
        seeded,
        "val-6",
        run_on="2026-06-07",
        measured_concentration_bp=290,
        measured_temperature_mdeg=67000,
        **acid,
    )
    report = validation_trend_report(seeded, "2026-06")
    assert (report["runs"], report["passed"], report["failed_runs"]) == (6, 3, 3)
    assert report["pass_rate_bp"] == 5000
    assert report["previous_period"] == "2026-05"
    assert (report["previous_runs"], report["previous_pass_rate_bp"]) == (1, 10000)
    assert report["pass_rate_delta_bp"] == -5000
    assert report["by_recipe"]["recipe-caustic"] == {"runs": 4, "passed": 1, "pass_rate_bp": 2500}
    assert report["by_recipe"]["recipe-acid"]["pass_rate_bp"] == 10000
    assert report["by_equipment"]["past-1"]["pass_rate_bp"] == 2500
    assert report["by_equipment"]["vat-1"] == {"runs": 2, "passed": 2, "pass_rate_bp": 10000}
    assert report["failure_mode_counts"] == {
        "concentration": 2,
        "temperature": 2,
        "contact": 1,
        "rinse_ph": 1,
    }
    assert report["failed_without_recipe"] == []
    repeats = report["repeat_failure_equipment"]
    assert [(row["equipment"], row["failed_runs"]) for row in repeats] == [("past-1", 3)]
    streaks = report["equipment_streaks"]
    assert streaks[0]["equipment"] == "past-1"
    assert (streaks[0]["trailing_failure_streak"], streaks[0]["longest_failure_streak"]) == (3, 3)
    assert streaks[0]["last_run_on"] == "2026-06-05" and streaks[0]["last_run_passed"] is False
    assert (streaks[1]["equipment"], streaks[1]["trailing_failure_streak"]) == ("vat-1", 0)
    active = {row["recipe"]: row for row in report["active_recipes"]}
    assert active["recipe-caustic"]["last_success_on"] == "2026-06-02"
    assert active["recipe-caustic"]["days_since_last_success"] == 28
    assert active["recipe-acid"]["days_since_last_success"] == 23
    assert active["recipe-sanitiser"]["days_since_last_success"] is None
    assert report["never_succeeded_recipes"] == ["recipe-sanitiser"]
    deviation = report["deviation"]
    assert deviation["measured_runs"] == 6
    assert deviation["mean_concentration_deviation_bp"] == -18  # floor(-105/6)
    assert deviation["mean_abs_concentration_deviation_bp"] == 20
    assert deviation["mean_temperature_above_min_mdeg"] == -167  # floor(-1000/6)
    assert deviation["mean_abs_temperature_deviation_mdeg"] == 3833
    empty = validation_trend_report(seeded, "2026-07")
    assert (empty["runs"], empty["pass_rate_bp"], empty["pass_rate_delta_bp"]) == (0, 0, None)
    assert empty["by_recipe"] == {} and empty["deviation"]["measured_runs"] == 0
    assert empty["deviation"]["mean_concentration_deviation_bp"] is None
    assert empty["never_succeeded_recipes"] == ["recipe-sanitiser"]


def _clear(seeded: SeedStore, code: str, cleared_on: str, *, acknowledge: bool = False) -> None:
    seeded.update("cip_alarm", code, action_taken="contained", cleared_on=cleared_on)
    if acknowledge:
        seeded.transition("cip_alarm", code, "acknowledged", QA)
    seeded.transition("cip_alarm", code, "cleared", MAKER)


def _chemical_scenario(seeded: SeedStore) -> None:
    seed_plant(seeded)
    make(seeded, "equipment", "vat-1", name="Vat 1", kind="vat")
    for code, equipment, on in (
        ("cip-2", "vat-1", "2026-06-11"),
        ("cip-3", "past-1", "2026-06-12"),
        ("cip-may", "past-1", "2026-05-10"),
    ):
        make(
            seeded,
            "cip_cycle",
            code,
            equipment=equipment,
            cycle_on=on,
            caustic_bp=200,
            temperature_mdeg=75000,
            duration_minutes=30,
            rinse_ph_centi=720,
        )
    seed_lot(seeded)
    seed_lot(seeded, "acid-1", chemical="acid", quantity_ml=100_000, concentration_bp=4000)
    seed_lot(seeded, "sanitiser-1", chemical="sanitiser", quantity_ml=50_000, concentration_bp=2000)
    seed_dose(seeded)
    seed_dose(seeded, "dose-2", cip_cycle="cip-2", chemical_lot="acid-1", dosed_ml=25_000)
    seed_dose(seeded, "dose-3", dosed_ml=10_000, solution_volume_ml=250_000)
    seed_dose(seeded, "dose-may", cip_cycle="cip-may")
    seed_dose(seeded, "dose-void", cip_cycle="cip-3")
    seeded.move("chemical_dose", "dose-void", "void")
    seed_check(
        seeded,
        "check-early",
        checked_on="2026-06-05",
        counted_ml=160_000,
        book_ml=160_000,
        variance_ml=0,
    )
    seed_check(seeded)
    seed_check(
        seeded,
        "check-acid",
        lot="acid-1",
        checked_on="2026-06-15",
        counted_ml=70_000,
        book_ml=80_000,
        variance_ml=-10_000,
    )
    seed_check(
        seeded,
        "check-sanitiser",
        lot="sanitiser-1",
        checked_on="2026-06-16",
        counted_ml=49_000,
        book_ml=50_000,
        variance_ml=-1000,
    )
    seed_reuse(seeded)
    seed_reuse(
        seeded,
        "reuse-2",
        equipment="vat-1",
        recorded_on="2026-06-03",
        recovered_ml=600_000,
        reused_ml=600_000,
        discharged_ml=0,
    )
    seed_alarm(seeded)
    _clear(seeded, "alarm-1", "2026-06-05", acknowledge=True)
    seed_alarm(seeded, "alarm-2", raised_on="2026-06-03", severity="major")
    _clear(seeded, "alarm-2", "2026-06-04")
    seed_alarm(
        seeded,
        "alarm-3",
        equipment="vat-1",
        raised_on="2026-06-04",
        alarm_type="rinse_ph",
        severity="minor",
    )
    seed_alarm(seeded, "alarm-4", equipment="vat-1", raised_on="2026-06-05", severity="major")
    _clear(seeded, "alarm-4", "2026-06-10")
    seed_alarm(seeded, "alarm-may", raised_on="2026-05-30", severity="major")
    _clear(seeded, "alarm-may", "2026-06-01")


def test_chemical_efficiency_doses_shrinkage_recovery_alarms(seeded: SeedStore) -> None:
    _chemical_scenario(seeded)
    report = chemical_efficiency_report(seeded, "2026-06")
    assert (report["cycles_in_period"], report["doses"], report["dosed_ml"]) == (3, 3, 55_000)
    assert report["active_chemical_ml"] == 25_000
    assert (report["dose_ml_per_cycle"], report["active_ml_per_cycle"]) == (27_500, 12_500)
    assert report["mean_achieved_deviation_bp"] == 0
    assert report["cost_cents_per_cycle"] is None
    assert "no lot price field" in str(report["basis"])
    assert report["doses_excluded_void_or_outside_period"] == 2
    caustic = report["by_chemical"]["caustic"]
    assert (caustic["doses"], caustic["cycles"], caustic["dosed_ml"]) == (2, 1, 30_000)
    assert (caustic["active_chemical_ml"], caustic["dose_ml_per_cycle"]) == (15_000, 30_000)
    acid = report["by_chemical"]["acid"]
    assert (acid["dosed_ml"], acid["active_chemical_ml"]) == (25_000, 10_000)
    assert report["by_equipment"]["past-1"]["active_ml_per_cycle"] == 15_000
    assert report["by_equipment"]["vat-1"]["dose_ml_per_cycle"] == 25_000
    shrinkage = report["shrinkage_by_lot"]
    assert [(row["lot"], row["shrinkage_bp"], row["shrinkage_ml"]) for row in shrinkage] == [
        ("acid-1", 1250, 10_000),
        ("caustic-1", 133, 2000),
    ]
    assert shrinkage[1]["checked_on"] == "2026-06-10"  # latest check, not the early one
    assert (shrinkage[0]["dosed_ml_in_period"], shrinkage[1]["dosed_ml_in_period"]) == (
        25_000,
        30_000,
    )
    assert report["checked_lots_not_dosed_in_period"] == ["sanitiser-1"]
    recovery = report["rinse_recovery_by_equipment"]
    assert [(row["equipment"], row["recovery_bp"]) for row in recovery] == [
        ("past-1", 7778),
        ("vat-1", 10000),
    ]
    assert (report["rinse_recovered_ml"], report["rinse_reused_ml"]) == (1_500_000, 1_300_000)
    assert report["rinse_recovery_bp"] == 8667
    alarms = report["alarms"]
    assert (alarms["alarms_raised"], alarms["alarms_cleared"], alarms["alarms_open"]) == (4, 3, 1)
    assert (alarms["mean_days_to_close"], alarms["median_days_to_close"]) == (3, 3)
    assert alarms["alarms_per_100_cycles_bp"] == 13333
    assert alarms["by_alarm_type"] == {"low_temperature": 3, "rinse_ph": 1}
    assert alarms["repeat_alarm_types"] == [
        {"alarm_type": "low_temperature", "alarms": 3, "share_bp": 7500}
    ]
    empty = chemical_efficiency_report(seeded, "2026-07")
    assert (empty["cycles_in_period"], empty["doses"], empty["dose_ml_per_cycle"]) == (0, 0, None)
    assert empty["alarms"]["alarms_per_100_cycles_bp"] is None
    assert empty["alarms"]["median_days_to_close"] is None
    assert empty["rinse_recovery_bp"] is None and empty["shrinkage_by_lot"] == []


def test_cip_analytics_commands_through_cli(cli: Cli) -> None:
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
    trend = cli.json("operations", "validation-trend", "2026-06")
    assert (trend["runs"], trend["pass_rate_bp"]) == (1, 10000)
    assert trend["never_succeeded_recipes"] == []
    efficiency = cli.json("operations", "chemical-efficiency", "2026-06")
    assert (efficiency["cycles_in_period"], efficiency["doses"]) == (0, 0)
    assert efficiency["cost_cents_per_cycle"] is None
