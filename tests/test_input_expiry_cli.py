"""Input expiry through the storage CLI command."""

from __future__ import annotations

from conftest import Cli


def test_input_expiry_command(cli_admin: Cli) -> None:
    storage = cli_admin.group("storage")
    storage.add(
        "starter-culture",
        "cult-flow",
        name="Flow Culture",
        supplier_name="Culture Co",
        received_on="2026-06-02",
        expires_on="2026-07-20",
        doses=12,
        strain="Lactococcus lactis",
    )
    storage.add(
        "rennet-lot",
        "ren-flow",
        name="Flow Rennet",
        received_on="2026-06-03",
        expires_on="2026-12-03",
        remaining_ml=4000,
        strength_imcu=2000,
        source="Rennet Co",
    )
    report = storage.json("input-expiry", "2026-06")
    assert report["period"] == "2026-06"
    assert report["cultures"]["received_in_period"] == 1
    assert report["cultures"]["active_doses_held"] == 12
    assert report["cultures"]["expiry_buckets"] == {"within_30d": 1}
    assert report["rennet"]["active_remaining_ml"] == 4000
    assert report["rennet"]["strength_weighted_ml"] == 8000
    assert report["wastage"]["culture_doses_at_risk_30d"] == 12
    assert report["previous"]["period"] == "2026-05"
    assert report["gaps"]["lot_price_cents"] is None


def test_input_expiry_command_refuses_bad_period(cli_admin: Cli) -> None:
    result = cli_admin.run("storage", "input-expiry", "2026-13", json_output=True)
    assert result.code != 0
    assert "invalid_period" in result.out + result.err
