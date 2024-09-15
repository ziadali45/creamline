"""Environment area: diversion rate, effluent consent breaches."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import Cli, SeedStore, refuses, seeder

from creamline.domain_environment import effluent_breaches, environment_summary


def seed_stream(seeded: SeedStore, code: str, destination: str) -> None:
    seeded.make("waste_stream", code, name=code, destination=destination)


seed_collection = seeder(
    "waste_collection",
    {
        "stream": "cardboard",
        "collected_on": "2026-06-05",
        "weight_grams": 40_000,
        "cost_cents": 1200,
    },
)


seed_sample = seeder(
    "effluent_sample",
    {
        "sampled_on": "2026-06-05",
        "discharge_ml": 2_000_000,
        "bod_mg_per_litre": 180,
        "cod_mg_per_litre": 390,
        "ph_centi": 720,
    },
    code="eff-1",
)


def test_diversion_rate_excludes_landfill(seeded: SeedStore) -> None:
    seed_stream(seeded, "cardboard", "recycling")
    seed_stream(seeded, "general", "landfill")
    seed_collection(seeded, "col-1")
    seed_collection(seeded, "col-2", stream="general", weight_grams=10_000, cost_cents=3000)
    seed_collection(seeded, "col-3", weight_grams=999_000)
    seeded.move("waste_collection", "col-3", "void")
    summary = environment_summary(seeded, date(2026, 6, 6))
    assert summary["diversion_bp"] == 8000  # 40 kg of 50 kg diverted
    assert summary["waste_grams_by_destination"] == {
        "recycling": 40_000,
        "landfill": 10_000,
    }
    assert summary["disposal_cost_cents"] == 4200


@pytest.mark.parametrize(
    ("field", "value", "fragment"),
    [
        ("bod_mg_per_litre", 400, "BOD"),
        ("cod_mg_per_litre", 900, "COD"),
        ("ph_centi", 520, "pH"),
        ("ph_centi", 960, "pH"),
    ],
)
def test_effluent_breach_needs_corrective_action(
    seeded: SeedStore, field: str, value: int, fragment: str
) -> None:
    with refuses("effluent_action_required") as caught:
        seed_sample(seeded, **{field: value})
    assert fragment in str(caught.value)
    seed_sample(seeded, **{field: value, "corrective_action": "diverted to holding tank"})
    breaches = effluent_breaches(seeded.get("effluent_sample", "eff-1"))
    assert len(breaches) == 1 and fragment in breaches[0]
    summary = environment_summary(seeded, date(2026, 6, 6))
    assert summary["effluent_breach_count"] == 1


def test_compliant_effluent_records_cleanly(seeded: SeedStore) -> None:
    seed_sample(seeded)
    assert effluent_breaches(seeded.get("effluent_sample", "eff-1")) == []
    summary = environment_summary(seeded, date(2026, 6, 6))
    assert summary["effluent_breach_count"] == 0
    assert summary["diversion_bp"] == 0


def test_environment_cli(cli_admin: Cli) -> None:
    environment_cli = cli_admin.group("environment")
    environment_cli.add(
        "effluent-sample",
        "eff-1",
        sampled_on=date.today().isoformat(),
        discharge_ml=2_000_000,
        bod_mg_per_litre=400,
        cod_mg_per_litre=390,
        ph_centi=720,
        corrective_action="aeration increased",
    )
    check = environment_cli.json("effluent-check", "eff-1")
    assert check["compliant"] is False
    assert "BOD" in check["breaches"][0]
    summary = environment_cli.json("summary")
    assert summary["effluent_breach_count"] == 1


seed_carbon = seeder(
    "carbon_record",
    {"period": "2026-06", "scope": "scope_1", "source": "gas", "kg_co2e": 1200},
)


def test_carbon_intensity_exact_and_missing_denominator(seeded: SeedStore) -> None:
    seed_carbon(seeded, "carbon-gas")
    seed_carbon(seeded, "carbon-power", scope="scope_2", source="electricity", kg_co2e=800)
    seed_carbon(seeded, "carbon-void", kg_co2e=9999)
    seeded.move("carbon_record", "carbon-void", "void")
    from creamline.domain_environment import carbon_intensity

    result = carbon_intensity(seeded, "2026-06")
    assert result["total_kg_co2e"] == 2000
    assert result["by_scope_kg"] == {"scope_1": 1200, "scope_2": 800}
    assert result["grams_co2e_per_kg_cheese"] is None
    with refuses("invalid_period"):
        seed_carbon(seeded, "carbon-bad", period="2026/06")


def test_carbon_intensity_with_yield(seeded: SeedStore) -> None:
    seed_carbon(seeded, "carbon-gas")
    # Yield record needs a vat batch; seed through the vats helper chain.
    from test_vats import seed_vat_batch

    seed_vat_batch(seeded)
    seeded.make(
        "yield_record",
        "yield-1",
        batch="batch-1",
        recorded_on="2026-06-10",
        milk_volume_ml=4_000_000,
        cheese_grams=420_000,
    )
    from creamline.domain_environment import carbon_intensity

    result = carbon_intensity(seeded, "2026-06")
    assert result["cheese_grams"] == 420_000
    assert result["grams_co2e_per_kg_cheese"] == 1200 * 1_000_000 // 420_000


def test_carbon_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "environment",
        "carbon-record",
        "carbon-gas",
        period="2026-06",
        scope="scope_1",
        source="gas",
        kg_co2e=1200,
    )
    result = cli_admin.json("environment", "carbon-intensity", "2026-06")
    assert result["total_kg_co2e"] == 1200
    assert result["by_source_kg"] == {"gas": 1200}
