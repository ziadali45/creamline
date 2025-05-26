"""CIP validation trend analytics exact figures and CLI smoke."""

from __future__ import annotations

from conftest import ADMIN, MAKER, Cli, SeedStore, make
from test_cip_validation import seed_recipe, seed_run

from creamline.domain_cip_analytics import validation_trend_report


def _activate(seeded: SeedStore, code: str) -> None:
    seeded.transition("cip_recipe", code, "approved", ADMIN)
    seeded.transition("cip_recipe", code, "active", MAKER)


def _recipes(seeded: SeedStore) -> None:
    variants = (
        ("recipe-caustic", {}),
        (
            "recipe-acid",
            dict(
                circuit="vat-circuit",
                chemical="acid",
                target_concentration_bp=300,
                min_temperature_mdeg=65000,
                contact_minutes=15,
            ),
        ),
        ("recipe-sanitiser", dict(circuit="filler-circuit", chemical="sanitiser")),
    )
    for code, overrides in variants:
        seed_recipe(seeded, code, **overrides)
        _activate(seeded, code)
    make(seeded, "equipment", "vat-1", name="Vat 1", kind="vat")


def test_validation_trend_pass_modes_streaks_and_stale_recipes(seeded: SeedStore) -> None:
    _recipes(seeded)
    acid = {"recipe": "recipe-acid", "equipment": "vat-1", "contact_minutes_actual": 15}
    runs = (
        (
            "val-may",
            dict(
                run_on="2026-05-20", measured_concentration_bp=200, measured_temperature_mdeg=70000
            ),
        ),
        ("val-1", {}),
        ("val-2", dict(run_on="2026-06-03", measured_concentration_bp=150, passed=0)),
        (
            "val-3",
            dict(
                run_on="2026-06-04",
                measured_concentration_bp=200,
                measured_temperature_mdeg=64000,
                passed=0,
            ),
        ),
        (
            "val-4",
            dict(
                run_on="2026-06-05",
                measured_concentration_bp=150,
                measured_temperature_mdeg=64000,
                contact_minutes_actual=12,
                rinse_ph_centi=910,
                passed=0,
            ),
        ),
        (
            "val-5",
            dict(
                run_on="2026-06-06",
                measured_concentration_bp=310,
                measured_temperature_mdeg=66000,
                **acid,
            ),
        ),
        (
            "val-6",
            dict(
                run_on="2026-06-07",
                measured_concentration_bp=290,
                measured_temperature_mdeg=67000,
                **acid,
            ),
        ),
    )
    for code, overrides in runs:
        seed_run(seeded, code, **overrides)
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


def test_cip_analytics_commands_through_cli(cli: Cli) -> None:
    cli.add_actor()
    ops = cli.group("operations")
    ops.add("equipment", "vat-9", name="Vat 9", kind="vat")
    ops.add(
        "cip-recipe",
        "recipe-acid-cli",
        circuit="vat-nine-circuit",
        chemical="acid",
        target_concentration_bp=320,
        min_temperature_mdeg=66000,
        contact_minutes=18,
    )
    ops.ok("cip-recipe", "transition", "recipe-acid-cli", "approved")
    ops.ok("cip-recipe", "transition", "recipe-acid-cli", "active")
    ops.add(
        "cip-validation-run",
        "run-july-1",
        recipe="recipe-acid-cli",
        equipment="vat-9",
        run_on="2026-07-03",
        measured_concentration_bp=315,
        measured_temperature_mdeg=68500,
        contact_minutes_actual=21,
        rinse_ph_centi=690,
        passed=1,
        operator="sam",
    )
    trend = ops.json("validation-trend", "2026-07")
    assert (trend["runs"], trend["pass_rate_bp"]) == (1, 10000)
    assert trend["never_succeeded_recipes"] == []
    efficiency = ops.json("chemical-efficiency", "2026-07")
    assert (efficiency["cycles_in_period"], efficiency["doses"]) == (0, 0)
    assert efficiency["cost_cents_per_cycle"] is None
