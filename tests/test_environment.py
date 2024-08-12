"""Environment area: diversion rate, effluent consent breaches."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import Cli, SeedStore, refuses, seed

from creamline.domain_environment import effluent_breaches, environment_summary


def seed_stream(seeded: SeedStore, code: str, destination: str) -> None:
    seeded.make("waste_stream", code, name=code, destination=destination)


def seed_collection(seeded: SeedStore, code: str, **overrides: object) -> None:
    seed(
        seeded,
        "waste_collection",
        code,
        {
            "stream": "cardboard",
            "collected_on": "2026-06-05",
            "weight_grams": 40_000,
            "cost_cents": 1200,
        },
        overrides,
    )


def seed_sample(seeded: SeedStore, code: str = "eff-1", **overrides: object) -> None:
    seed(
        seeded,
        "effluent_sample",
        code,
        {
            "sampled_on": "2026-06-05",
            "discharge_ml": 2_000_000,
            "bod_mg_per_litre": 180,
            "cod_mg_per_litre": 390,
            "ph_centi": 720,
        },
        overrides,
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
    cli_admin.add(
        "environment",
        "effluent-sample",
        "eff-1",
        sampled_on=date.today().isoformat(),
        discharge_ml=2_000_000,
        bod_mg_per_litre=400,
        cod_mg_per_litre=390,
        ph_centi=720,
        corrective_action="aeration increased",
    )
    check = cli_admin.json("environment", "effluent-check", "eff-1")
    assert check["compliant"] is False
    assert "BOD" in check["breaches"][0]
    summary = cli_admin.json("environment", "summary")
    assert summary["effluent_breach_count"] == 1
