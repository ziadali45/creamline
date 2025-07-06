"""Effluent analytics: headroom trend, coverage, discharge load."""

from __future__ import annotations

from conftest import LOAD_DEFAULTS, QA, Cli, SeedStore, seeder
from test_effluent import seed_consent, seed_ph_consent, seed_result
from test_environment import seed_sample
from test_environment_depth import seed_discharge
from test_suppliers import seed_supplier
from test_vats import seed_completed_batch

from creamline.domain_effluent_analytics import consent_headroom_report

seed_intake_load = seeder("milk_intake", LOAD_DEFAULTS, code="load-1")
# consent, code, sampled_on, measured_value
RESULTS = [
    ("consent-bod", "res-1", "2026-06-02", 100),
    ("consent-bod", "res-2", "2026-06-10", 200),
    ("consent-bod", "res-3", "2026-06-20", 300),
    ("consent-bod", "res-4", "2026-06-28", 200),
    ("consent-ph", "res-5", "2026-06-05", 550),
    ("consent-ph", "res-6", "2026-06-25", 720),
]


def _effluent_june(seeded: SeedStore) -> dict[str, object]:
    seed_consent(seeded)
    seed_ph_consent(seeded)
    seed_consent(seeded, "consent-ammonia", parameter="ammonia", limit_max=10)
    for consent, code, sampled_on, measured in RESULTS:
        seed_result(seeded, code, consent=consent, sampled_on=sampled_on, measured_value=measured)
    seed_discharge(seeded)
    seed_discharge(
        seeded,
        "dis-2",
        discharged_on="2026-06-14",
        volume_ml=1_000_000,
        bod_mg_per_litre=300,
        cod_mg_per_litre=None,
        suspended_solids_mg_per_litre=500,
    )
    seed_sample(seeded, "eff-june")
    seed_sample(
        seeded,
        "eff-2",
        sampled_on="2026-06-19",
        discharge_ml=1_000_000,
        bod_mg_per_litre=300,
        corrective_action="aeration raised",
    )
    seed_supplier(seeded)
    seed_intake_load(seeded, volume_ml=6_000_000)
    seeded.move("milk_intake", "load-1", "accepted", QA)
    seed_completed_batch(seeded, actual_cheese_grams=400_000, whey_ml=3_500_000)
    return consent_headroom_report(seeded, "2026-06")


def test_headroom_trend_and_coverage_exact(seeded: SeedStore) -> None:
    report = _effluent_june(seeded)
    rows = {row["parameter"]: row for row in report["parameters"]}  # type: ignore[union-attr]
    bod = rows["bod"]
    assert (bod["samples"], bod["mean"], bod["median"]) == (4, 200, 200)
    assert (bod["minimum"], bod["maximum"], bod["limit_max"]) == (100, 300, 250)
    assert bod["headroom_bp"] == -2000 and bod["mean_headroom_bp"] == 2000
    assert bod["exceedances"] == 1 and bod["exceedance_share_bp"] == 2500
    worst = bod["worst_exceedance"]
    assert worst["result"] == "res-3" and worst["excess"] == 50 and worst["excess_bp"] == 2000
    assert worst["side"] == "above_max" and worst["sampled_on"] == "2026-06-20"
    assert (bod["first_half_mean"], bod["second_half_mean"]) == (150, 250)
    assert bod["trend_delta"] == 100 and bod["trend_delta_bp"] == 6667
    assert bod["unit"] == "mg_per_litre" and bod["consent_status"] == "active"
    assert (bod["first_half_samples"], bod["second_half_samples"]) == (2, 2)
    coverage = bod["coverage"]
    assert coverage["sampled_days"] == 4 and coverage["period_days"] == 30
    assert coverage["coverage_bp"] == 1333
    assert coverage["longest_unsampled_stretch_days"] == 9
    assert len(coverage["days_without_sample"]) == 26
    assert "2026-06-01" in coverage["days_without_sample"]
    assert "2026-06-02" not in coverage["days_without_sample"]
    ph = rows["ph"]
    assert (ph["mean"], ph["minimum"], ph["maximum"]) == (635, 550, 720)
    assert ph["headroom_bp"] == 2000 and ph["mean_headroom_bp"] == 2944
    assert ph["worst_exceedance"]["side"] == "below_min"
    assert ph["worst_exceedance"]["excess_bp"] == 556
    assert ph["trend_delta"] == 170 and ph["trend_delta_bp"] == 3091
    assert report["results"] == 6 and report["exceedances"] == 2
    assert report["orphan_results"] == []
    unsampled = report["active_consents_without_samples"]
    assert [row["parameter"] for row in unsampled] == ["ammonia"]  # type: ignore[union-attr]


def test_discharge_volume_load_and_register_exact(seeded: SeedStore) -> None:
    june = _effluent_june(seeded)
    discharge = june["discharge"]  # type: ignore[assignment]
    assert discharge["discharge_days"] == 2 and discharge["total_volume_ml"] == 3_000_000
    assert discharge["mean_daily_ml"] == 1_500_000
    assert discharge["peak_day"] == {
        "discharge": "dis-1",
        "discharged_on": "2026-06-12",
        "volume_ml": 2_000_000,
    }
    assert len(discharge["days_without_discharge"]) == 28
    assert discharge["milk_processed_ml"] == 4_000_000
    assert discharge["milk_intake_accepted_ml"] == 6_000_000
    assert discharge["ml_per_1000l_milk_processed"] == 750_000
    assert discharge["ml_per_1000l_milk_intake"] == 500_000
    loads = {row["parameter"]: row for row in june["loads"]}  # type: ignore[union-attr]
    # BOD: 2.0M ml x 200 + 1.0M x 300 mg/L = 700g; weighted mean 233.
    assert loads["bod"]["load_grams"] == 700 and loads["bod"]["load_kg_x1000"] == 700
    assert loads["bod"]["load_kg"] == 0
    assert loads["bod"]["volume_weighted_mean_mg_per_litre"] == 233
    assert loads["cod"]["measured_days"] == 1 and loads["cod"]["unmeasured_days"] == 1
    assert loads["cod"]["load_grams"] == 800
    assert loads["bod"]["measured_volume_ml"] == 3_000_000
    assert loads["cod"]["measured_volume_ml"] == 2_000_000
    assert loads["suspended_solids"]["load_grams"] == 1100
    assert loads["suspended_solids"]["load_kg"] == 1
    assert loads["suspended_solids"]["volume_weighted_mean_mg_per_litre"] == 366
    register = june["sample_register"]  # type: ignore[assignment]
    assert register["samples"] == 2 and register["discharge_ml"] == 3_000_000
    assert register["breach_samples"] == 1
    assert any("ammonia" in gap for gap in june["gaps"])  # type: ignore[union-attr]


def test_empty_period_states_absent_denominators(seeded: SeedStore) -> None:
    seed_consent(seeded, "consent-nh3", parameter="ammonia", limit_max=5)
    report = consent_headroom_report(seeded, "2026-07")
    assert report["parameters"] == [] and report["exceedances"] == 0
    assert report["discharge"]["total_volume_ml"] == 0  # type: ignore[index]
    assert report["discharge"]["peak_day"] is None  # type: ignore[index]
    assert report["discharge"]["ml_per_1000l_milk_processed"] is None  # type: ignore[index]
    assert [row["parameter"] for row in report["active_consents_without_samples"]] == ["ammonia"]  # type: ignore[union-attr]


def test_consent_headroom_cli(cli_admin: Cli) -> None:
    env = cli_admin.group("environment")
    env.add(
        "discharge-consent",
        "consent-cli",
        parameter="bod",
        limit_max=200,
        unit="mg_per_litre",
        valid_from="2026-02-01",
        valid_to="2027-01-31",
    )
    env.add(
        "consent-result",
        "res-cli",
        consent="consent-cli",
        sampled_on="2026-06-11",
        measured_value=100,
    )
    report = env.json("consent-headroom", "2026-06")
    assert report["parameters"][0]["headroom_bp"] == 5000
    assert report["parameters"][0]["coverage"]["sampled_days"] == 1
