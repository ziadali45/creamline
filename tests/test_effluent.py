"""Effluent depth: consents, results, water balance, utility bills."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore, refuses, seeder
from test_operations import seed_energy_contract

from creamline.domain_effluent import days_in_period, expected_bill_cents
from creamline.domain_effluent_reports import (
    consent_compliance,
    peak_demand_report,
    utility_bill_report,
    water_balance_report,
)

seed_consent = seeder(
    "discharge_consent",
    {
        "parameter": "bod",
        "limit_max": 250,
        "unit": "mg_per_litre",
        "valid_from": "2026-01-01",
        "valid_to": "2026-12-31",
        "authority": "River Authority",
    },
    code="consent-bod",
)
seed_result = seeder(
    "consent_result",
    {"consent": "consent-bod", "sampled_on": "2026-06-10", "measured_value": 180},
    code="res-1",
)
seed_balance = seeder(
    "water_balance",
    {
        "period": "2026-06",
        "intake_ml": 10_000_000,
        "process_ml": 4_000_000,
        "cip_ml": 2_500_000,
        "domestic_ml": 500_000,
        "effluent_ml": 2_600_000,
        "unaccounted_ml": 400_000,
    },
    code="wb-2026-06",
)
seed_bill = seeder(
    "utility_bill",
    {"contract": "elec-2026", "period": "2026-06", "units": 2000, "billed_cents": 52_600},
    code="bill-2026-06",
)
seed_peak = seeder(
    "demand_peak",
    {
        "utility": "electricity_kwh",
        "occurred_on": "2026-06-12",
        "peak_units": 420,
        "duration_minutes": 45,
        "cause": "pasteuriser and chiller overlap",
    },
    code="peak-1",
)


def test_consent_one_active_per_parameter_and_ph_band(seeded: SeedStore) -> None:
    seed_consent(seeded)
    with refuses("discharge_consent_already_active"):
        seed_consent(seeded, "consent-bod-2")
    with refuses("discharge_consent_limit_min"):
        seed_consent(seeded, "consent-cod", parameter="cod", limit_min=10)
    with refuses("discharge_consent_ph_band"):
        seed_consent(seeded, "consent-ph", parameter="ph", limit_max=900, unit="centi_ph")
    seed_consent(
        seeded,
        "consent-ph",
        parameter="ph",
        limit_max=900,
        limit_min=600,
        unit="centi_ph",
    )
    with refuses("discharge_consent_window"):
        seed_consent(
            seeded,
            "consent-ammonia",
            parameter="ammonia",
            valid_from="2026-12-31",
            valid_to="2026-01-01",
        )
    seeded.move("discharge_consent", "consent-bod", "suspended")
    seed_consent(seeded, "consent-bod-2", limit_max=200)


def test_result_inside_validity_and_breach_reporting(seeded: SeedStore) -> None:
    seed_consent(seeded)
    with refuses("consent_result_outside_validity"):
        seed_result(seeded, sampled_on="2027-01-05")
    seed_result(seeded)
    seed_result(seeded, "res-2", sampled_on="2026-06-20", measured_value=300)
    report = consent_compliance(seeded, "2026-06")
    assert report["results"] == 2
    assert report["breach_count"] == 1
    assert report["breaches"][0]["measured_value"] == 300
    assert report["parameters"][0]["worst_headroom_bp"] == -2000
    assert consent_compliance(seeded, "2026-07")["results"] == 0


def test_ph_result_below_band_breaches(seeded: SeedStore) -> None:
    seed_consent(
        seeded,
        "consent-ph",
        parameter="ph",
        limit_max=900,
        limit_min=600,
        unit="centi_ph",
    )
    seed_result(seeded, consent="consent-ph", measured_value=550)
    seed_result(seeded, "res-2", consent="consent-ph", sampled_on="2026-06-11", measured_value=720)
    report = consent_compliance(seeded, "2026-06")
    assert report["breach_count"] == 1
    assert report["parameters"][0]["parameter"] == "ph"


def test_water_balance_identity_and_shares(seeded: SeedStore) -> None:
    with refuses("water_balance_identity"):
        seed_balance(seeded, unaccounted_ml=399_999)
    seed_balance(seeded)
    with refuses("water_balance_already_recorded"):
        seed_balance(seeded, "wb-dupe")
    report = water_balance_report(seeded, "2026-06")
    assert report["recorded"] is True
    assert report["shares_bp"]["process_ml"] == 4000
    assert report["shares_bp"]["unaccounted_ml"] == 400
    assert report["unaccounted_flagged"] is False
    seed_balance(
        seeded,
        "wb-2026-07",
        period="2026-07",
        effluent_ml=1_900_000,
        unaccounted_ml=1_100_000,
    )
    july = water_balance_report(seeded, "2026-07")
    assert july["unaccounted_flagged"] is True
    assert [row["period"] for row in july["trend"]] == ["2026-06", "2026-07"]


def test_bill_expected_arithmetic_and_verify_gate(seeded: SeedStore) -> None:
    seed_energy_contract(seeded, "elec-2026")
    seeded.move("energy_contract", "elec-2026", "active")
    contract = seeded.get("energy_contract", "elec-2026")
    assert days_in_period("2026-06") == 30
    assert days_in_period("2028-02") == 29
    # 2000 kWh at 24.5c = 49000c, standing 120c x 30 days = 3600c.
    assert expected_bill_cents(contract, "2026-06", 2000) == 52_600
    seed_bill(seeded, billed_cents=58_000)
    with refuses("utility_bill_duplicate"):
        seed_bill(seeded, "bill-dupe")
    with refuses("utility_bill_variance"):
        seeded.move("utility_bill", "bill-2026-06", "verified", actor=ADMIN)
    seeded.move("utility_bill", "bill-2026-06", "disputed")
    report = utility_bill_report(seeded, "2026-06")
    assert report["variance_cents"] == 5_400
    assert report["disputed_cents"] == 58_000
    seeded.update("utility_bill", "bill-2026-06", billed_cents=52_700)
    seeded.move("utility_bill", "bill-2026-06", "verified", actor=ADMIN)
    assert utility_bill_report(seeded, "2026-06")["variance_cents"] == 100


def test_demand_peak_one_per_utility_day(seeded: SeedStore) -> None:
    seed_peak(seeded)
    with refuses("demand_peak_duplicate"):
        seed_peak(seeded, "peak-2", peak_units=430)
    seed_peak(seeded, "peak-2", occurred_on="2026-06-13", peak_units=380, duration_minutes=30)
    seed_peak(seeded, "peak-3", utility="steam_kg", peak_units=900, duration_minutes=60)
    report = peak_demand_report(seeded, "2026-06")
    assert report["peaks"] == 3
    electricity = report["utilities"][0]
    assert electricity["utility"] == "electricity_kwh"
    assert electricity["highest_peak_units"] == 420
    assert electricity["peak_minutes"] == 75
    assert electricity["average_peak_units"] == 400


def test_effluent_cli(cli_admin: Cli) -> None:
    environment = cli_admin.group("environment")
    environment.add(
        "discharge-consent",
        "consent-bod",
        parameter="bod",
        limit_max=250,
        unit="mg_per_litre",
        valid_from="2026-01-01",
        valid_to="2026-12-31",
    )
    environment.add(
        "consent-result",
        "res-1",
        consent="consent-bod",
        sampled_on="2026-06-10",
        measured_value=180,
    )
    compliance = environment.json("consent-compliance", "2026-06")
    assert compliance["results"] == 1
    assert compliance["breach_count"] == 0
    environment.add(
        "water-balance",
        "wb-2026-06",
        period="2026-06",
        intake_ml=10_000_000,
        process_ml=4_000_000,
        cip_ml=2_500_000,
        domestic_ml=500_000,
        effluent_ml=2_600_000,
        unaccounted_ml=400_000,
    )
    balance = environment.json("water-balance-trend", "2026-06")
    assert balance["intake_ml"] == 10_000_000
    peaks = environment.json("peak-demand", "2026-06")
    assert peaks["peaks"] == 0
    bills = environment.json("utility-bills", "2026-06")
    assert bills["bills"] == 0
