"""Water integrity through the environment CLI command."""

from __future__ import annotations

from conftest import Cli


def test_water_integrity_command(cli_admin: Cli) -> None:
    environment = cli_admin.group("environment")
    environment.add(
        "water-meter-reading",
        "wm-flow-open",
        meter="flow",
        read_on="2026-05-31",
        reading_ml=1_000_000,
    )
    environment.add(
        "water-meter-reading",
        "wm-flow-close",
        meter="flow",
        read_on="2026-06-30",
        reading_ml=1_600_000,
        estimated=1,
    )
    environment.add(
        "water-balance",
        "wb-flow",
        period="2026-06",
        intake_ml=750_000,
        process_ml=300_000,
        cip_ml=200_000,
        domestic_ml=50_000,
        effluent_ml=150_000,
        unaccounted_ml=50_000,
    )
    report = environment.json("water-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["meters"][0]["usage_ml"] == 600_000
    assert report["meters"][0]["daily_usage_ml"] == 20_000
    assert report["integrity"]["estimated_bp"] == 10000
    assert report["reconciliation"]["meter_share_of_intake_bp"] == 8000
    assert report["reconciliation"]["intake_less_meter_ml"] == 150_000
    assert report["previous"]["period"] == "2026-05"
    assert report["gaps"]["rollover_count"] is None


def test_water_integrity_command_refuses_bad_period(cli_admin: Cli) -> None:
    result = cli_admin.run("environment", "water-integrity", "2026-13", json_output=True)
    assert result.code != 0
    assert "invalid_period" in result.out + result.err
