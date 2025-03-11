"""Dairy area: separation balance, churn ceiling, yoghurt pH band, whey."""

from __future__ import annotations

import pytest
from conftest import Cli, SeedStore, refuses, seed, seeder
from test_storage import seed_silo
from test_vats import seed_vat_batch

from creamline.domain_dairy import churn_yield, dairy_summary, max_butter_grams

seed_whey = seeder(
    "whey_batch",
    {
        "batch": "batch-1",
        "collected_on": "2026-06-02",
        "protein_bp": 80,
        "volume_ml": 3_500_000,
        "disposition": "animal_feed",
    },
)

seed_whey_contract = seeder(
    "whey_contract",
    {
        "buyer": "Pig Farm Co",
        "price_cents_per_1000l": 2500,
        "starts_on": "2026-01-01",
        "ends_on": "2026-12-31",
    },
)


def seed_cream(seeded: SeedStore, code: str = "cream-1", **overrides: object) -> None:
    if seeded.find("silo", "silo-1") is None:
        seed_silo(seeded)
    seed(
        seeded,
        "cream_batch",
        code,
        {
            "silo": "silo-1",
            "separated_on": "2026-06-05",
            "input_ml": 1_000_000,
            "cream_ml": 120_000,
            "skim_ml": 880_000,
            "fat_bp": 4000,
        },
        overrides,
    )


def seed_yoghurt(seeded: SeedStore, code: str = "yog-1", **overrides: object) -> None:
    if seeded.find("silo", "silo-1") is None:
        seed_silo(seeded)
    seed(
        seeded,
        "yoghurt_batch",
        code,
        {
            "silo": "silo-1",
            "cultured_on": "2026-06-05",
            "milk_ml": 500_000,
            "incubation_minutes": 360,
            "incubation_mdeg": 43_000,
            "final_ph_milli": 4500,
        },
        overrides,
    )


def test_separation_must_reconcile_exactly(seeded: SeedStore) -> None:
    with refuses("separation_balance"):
        seed_cream(seeded, skim_ml=879_999)
    seed_cream(seeded)
    assert seeded.get("cream_batch", "cream-1")["status"] == "separated"


def test_churn_ceiling_and_cream_consumption(seeded: SeedStore) -> None:
    seed_cream(seeded)
    cream = seeded.get("cream_batch", "cream-1")
    # 120 kg cream at 40% fat = 48 kg fat; ceiling with moisture 60 kg.
    assert max_butter_grams(cream) == 60_000
    churn = {"cream_batch": "cream-1", "churned_on": "2026-06-06"}
    with refuses("churn_yield_impossible"):
        seeded.make("butter_churn", "churn-x", butter_grams=60_001, **churn)
    seeded.make("butter_churn", "churn-1", butter_grams=54_000, salt_bp=150, **churn)
    assert seeded.get("cream_batch", "cream-1")["status"] == "churned"
    with refuses("cream_not_available"):
        seeded.make("butter_churn", "churn-2", butter_grams=1000, **churn)
    report = churn_yield(seeded, "churn-1")
    assert report["recovery_bp"] == 9000  # 54 kg of the 60 kg ceiling


@pytest.mark.parametrize("ph", [None, 4100, 4800])
def test_yoghurt_sets_only_inside_ph_band(seeded: SeedStore, ph: object) -> None:
    seed_yoghurt(seeded, final_ph_milli=ph)
    with refuses("yoghurt_ph_band"):
        seeded.move("yoghurt_batch", "yog-1", "set")
    seeded.update("yoghurt_batch", "yog-1", final_ph_milli=4500, actor="mia")
    assert seeded.move("yoghurt_batch", "yog-1", "set")["status"] == "set"


def test_whey_disposition_totals(seeded: SeedStore) -> None:
    seed_vat_batch(seeded)
    seed_whey(seeded, "whey-1")
    seed_whey(seeded, "whey-2", volume_ml=500_000, disposition="ricotta")
    seeded.move("whey_batch", "whey-2", "used")
    seed_whey(seeded, "whey-3", volume_ml=100_000, disposition="disposal")
    seeded.move("whey_batch", "whey-3", "disposed")
    summary = dairy_summary(seeded)
    assert summary["whey_ml_by_disposition"] == {
        "animal_feed": 3_500_000,
        "ricotta": 500_000,
    }
    assert summary["butter_grams_total"] == 0


def test_dairy_cli(cli_admin: Cli) -> None:
    dairy_cli = cli_admin.group("dairy")
    cli_admin.add(
        "storage", "silo", "silo-1", name="Silo 1", capacity_ml="10000000", contents="raw_milk"
    )
    dairy_cli.add(
        "cream-batch",
        "cream-1",
        silo="silo-1",
        separated_on="2026-06-05",
        input_ml=1_000_000,
        cream_ml=120_000,
        skim_ml=880_000,
        fat_bp=4000,
    )
    dairy_cli.add(
        "butter-churn",
        "churn-1",
        cream_batch="cream-1",
        churned_on="2026-06-06",
        butter_grams=54_000,
    )
    report = dairy_cli.json("churn-yield", "churn-1")
    assert report["ceiling_grams"] == 60_000
    summary = dairy_cli.json("summary")
    assert summary["butter_grams_total"] == 54_000
    assert summary["churns"] == 1


def test_whey_value_under_contract_and_shortfall(seeded: SeedStore) -> None:
    from test_vats import seed_vat_batch

    seed_vat_batch(seeded)
    seed_whey(seeded, "whey-1")
    seeded.move("whey_batch", "whey-1", "used")
    seed_whey(seeded, "whey-2", volume_ml=500_000, disposition="ricotta")
    seeded.move("whey_batch", "whey-2", "used")
    from creamline.domain_dairy import whey_value

    unpriced = whey_value(seeded, "2026-06")
    assert unpriced["animal_feed_volume_ml"] == 3_500_000
    assert unpriced["value_cents"] is None
    with refuses("whey_contract_window"):
        seed_whey_contract(seeded, "whey-bad", starts_on="2026-06-01", ends_on="2026-05-01")
    seed_whey_contract(seeded, "whey-2026", min_monthly_ml=4_000_000)
    seeded.move("whey_contract", "whey-2026", "active")
    priced = whey_value(seeded, "2026-06")
    # 3500 litres at 2500 cents per 1000 litres.
    assert priced["value_cents"] == 8750
    assert priced["shortfall_ml"] == 500_000
    assert whey_value(seeded, "2027-06")["value_cents"] is None
