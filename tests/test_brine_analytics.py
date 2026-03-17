"""Brine management analytics: exact tank, correction and forecast figures."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses_period
from test_moulding import seed_brine, seed_brine_test, seed_immersion, seed_run

from creamline.domain_brine_analytics import brine_management_report

_TANKS = (  # code, concentration, volume_ml, made_on, max_reuses
    ("brine-a", 2000, 2_000_000, "2026-05-01", 10),
    ("brine-b", 1900, 1_000_000, "2026-06-05", 2),
    ("brine-c", 1500, 500_000, "2026-04-15", 5),
    ("brine-d", 2100, 800_000, "2026-03-01", 20),
    ("brine-e", 2000, 400_000, "2026-05-10", 10),
)  # fmt: skip
_TESTS = (  # code, brine, on, concentration, action, salt_g, ph_centi, temperature_mdeg
    ("t-a1", "brine-a", "2026-05-06", 1700, "none", 0, 520, 12_000),
    ("t-a2", "brine-a", "2026-05-20", 1500, "salt_added", 30_000, None, None),
    ("t-d1", "brine-d", "2026-05-15", 2100, "none", 0, 510, 11_000),
    ("t-e1", "brine-e", "2026-05-18", 2000, "none", 0, 500, 10_000),
    ("t-a3", "brine-a", "2026-06-03", 1850, "none", 0, 540, 13_000),
    ("t-b1", "brine-b", "2026-06-06", 2700, "water_added", 0, 600, 14_000),
    ("t-b2", "brine-b", "2026-06-13", 2400, "none", 0, 590, None),
    ("t-a4", "brine-a", "2026-06-17", 1750, "salt_added", 20_000, 530, None),
    ("t-a5", "brine-a", "2026-06-24", 1950, "none", 0, 550, 12_500),
    ("t-b3", "brine-b", "2026-06-27", 1550, "salt_added", 5_000, None, None),
)  # fmt: skip
_IMMERSIONS = (  # code, brine, run, wheels, on, planned_hours, removed_on or void
    ("imm-may", "brine-a", "run-1", 5, "2026-05-28", 24, "2026-05-30"),
    ("imm-a1", "brine-a", "run-1", 20, "2026-06-04", 48, "2026-06-06"),
    ("imm-a2", "brine-a", "run-1", 10, "2026-06-11", 24, None),
    ("imm-a3", "brine-a", "run-2", 12, "2026-06-18", 36, "2026-06-20"),
    ("imm-b1", "brine-b", "run-2", 8, "2026-06-19", 24, None),
    ("imm-b2", "brine-b", "run-1", 6, "2026-06-25", 12, "void"),
)  # fmt: skip


def _brine_scenario(seeded: SeedStore) -> dict:
    seed_run(seeded)
    seed_run(seeded, "run-2", moulded_on="2026-06-10")
    for code, concentration, volume, made, max_reuses in _TANKS:
        seed_brine(seeded, code, concentration_bp=concentration, volume_ml=volume,
                   made_on=made, max_reuses=max_reuses)  # fmt: skip
    seeded.move("brine_batch", "brine-d", "spent")
    seeded.update("brine_batch", "brine-c", reuse_count=2)
    for code, brine, on, concentration, action, salt, ph, temperature in _TESTS:
        seed_brine_test(seeded, code, brine=brine, tested_on=on, concentration_bp=concentration,
                        action=action, salt_added_grams=salt, ph_centi=ph,
                        temperature_mdeg=temperature)  # fmt: skip
    for code, brine, run, wheels, on, hours, outcome in _IMMERSIONS:
        seed_immersion(seeded, code, brine=brine, run=run, wheel_count=wheels,
                       immersed_on=on, planned_hours=hours)  # fmt: skip
        if outcome == "void":
            seeded.move("brine_immersion", code, "void")
        elif outcome:
            seeded.update("brine_immersion", code, removed_on=outcome)
            seeded.move("brine_immersion", code, "removed")
    return brine_management_report(seeded, "2026-06")


def test_tank_register_and_reuse(seeded: SeedStore) -> None:
    tanks = _brine_scenario(seeded)["tanks"]
    assert (tanks["by_status"], tanks["active_volume_ml"], tanks["active_tested"]) == (
        {"active": 4, "spent": 1}, 3_900_000, 3)  # fmt: skip
    assert (tanks["volume_weighted_concentration_bp"],
            tanks["in_band_active_volume_bp"]) == (1794, 6154)  # fmt: skip
    ages = tanks["active_age_days_at_period_end"]
    assert (ages["mean"], ages["median"], ages["min"], ages["max"]) == (53, 55, 25, 76)
    utilisation = tanks["reuse_utilisation_bp"]
    assert (utilisation["mean"], utilisation["median"], utilisation["max"]) == (4500, 4000, 10000)
    assert (tanks["near_reuse_limit_8000bp"], tanks["exhausted_but_active"],
            tanks["never_tested_active"]) == (["brine-b"], ["brine-b"], ["brine-c"])  # fmt: skip
    assert tanks["untested_over_30d_at_period_end"] == {"brine-e": 43}
    assert tanks["unexplained_reuse_delta"] == {"brine-c": 2}


def test_testing_corrections_and_episodes(seeded: SeedStore) -> None:
    testing = _brine_scenario(seeded)["testing"]
    gaps = testing["gap_days_between_tests"]
    assert (gaps["count"], gaps["mean"], gaps["median"], gaps["min"], gaps["max"]) == (
        6,
        11,
        14,
        7,
        14,
    )
    ph, temperature = testing["ph_centi_in_period"], testing["temperature_mdeg_in_period"]
    assert (ph["mean"], ph["median"], testing["ph_missing_bp_in_period"]) == (562, 550, 1667)
    assert (temperature["mean"], temperature["median"],
            testing["temperature_missing_bp_in_period"]) == (13166, 13000, 5000)  # fmt: skip
    corrections = testing["corrections"]
    salt = corrections["by_action"]["salt_added"]
    assert (salt["corrections"], salt["with_follow_up"], salt["delta_bp"]["mean"],
            salt["toward_target"], salt["toward_target_bp"]) == (2, 1, 200, 1, 10000)  # fmt: skip
    assert (salt["salt_added_grams"], salt["salt_grams_per_1000l"]["mean"]) == (25_000, 7500)
    water = corrections["by_action"]["water_added"]
    assert (water["corrections"], water["delta_bp"]["mean"], water["toward_target_bp"]) == (
        1, -300, 10000)  # fmt: skip
    assert corrections["by_action"]["replaced"]["corrections"] == 0
    assert corrections["salt_grams_per_bp_gained"]["mean"] == 100
    assert corrections["without_follow_up_by_period_end"] == ["t-b3"]
    episodes = testing["episodes"]
    assert (
        episodes["episodes"],
        episodes["longest_episode_tests"],
        episodes["recovery_days"]["mean"],
        episodes["recovery_days"]["median"],
    ) == (3, 1, 10, 10)
    assert (episodes["unrecovered_tanks"], episodes["tanks_ever_out_of_band"],
            episodes["out_of_band_tests_bp_all_time"]) == (
        ["brine-b"], ["brine-a", "brine-b"], 3000)  # fmt: skip


def test_load_forecast_and_previous(seeded: SeedStore) -> None:
    report = _brine_scenario(seeded)
    load = report["load"]
    assert (load["wheels_per_1000l_active_volume_x100"],
            load["planned_wheel_hours_per_1000l_x100"]) == (1282, 46769)  # fmt: skip
    wheels = load["immersion_wheel_count"]
    assert (wheels["mean"], wheels["median"], wheels["min"], wheels["max"]) == (12, 11, 8, 20)
    assert (load["void_bp_of_dated_immersions"], load["repeat_runs_in_period"]) == (
        2000, {"run-1": 2, "run-2": 2})  # fmt: skip
    assert (load["still_immersed_at_period_end"], load["still_immersed_wheels"],
            load["still_immersed_age_days"]["mean"]) == (2, 18, 15)  # fmt: skip
    forecast = {row["brine"]: row for row in load["forecast"]}
    assert (forecast["brine-a"]["reuses_remaining"], forecast["brine-a"]["period_immersions"],
            forecast["brine-a"]["periods_of_life_x100"]) == (6, 3, 200)  # fmt: skip
    assert (forecast["brine-b"]["periods_of_life_x100"],
            forecast["brine-c"]["periods_of_life_x100"]) == (0, None)  # fmt: skip
    assert (
        load["exhausted_within_next_period_at_period_rate"],
        load["active_without_period_immersions"],
    ) == (["brine-b"], ["brine-c", "brine-e"])
    previous = report["previous_period"]
    assert (
        previous["period"],
        previous["recorded_tests"],
        previous["tests_delta"],
        previous["immersions"],
        previous["immersions_delta"],
    ) == ("2026-05", 4, 2, 1, 3)
    assert (previous["salt_added_grams"], previous["salt_added_delta_bp"]) == (30_000, -1666)
    assert (
        report["microbial_load_cfu"],
        report["salt_cost_cents"],
        report["tank_turnover_timing"],
        report["actual_immersion_hours"],
    ) == (None, None, None, None)


def test_brine_empty_period(seeded: SeedStore) -> None:
    empty = brine_management_report(seeded, "2026-06")
    assert (empty["tanks"]["active_volume_ml"],
            empty["tanks"]["volume_weighted_concentration_bp"],
            empty["load"]["wheels_per_1000l_active_volume_x100"]) == (0, None, None)  # fmt: skip
    refuses_period(lambda: brine_management_report(seeded, "2026-13"))


def test_brine_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("moulding").json("brine-management", "2026-06")
    assert (result["tanks"]["active_volume_ml"], result["microbial_load_cfu"]) == (0, None)
