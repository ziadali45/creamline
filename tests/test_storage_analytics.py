"""Storage utilisation analytics: ledger, margins, expiry risk."""

from __future__ import annotations

from conftest import Cli, make
from test_storage import (
    accepted_load,
    seed_culture,
    seed_pasteurisation,
    seed_propagation,
    seed_transfer,
)

from creamline.domain_storage_analytics import storage_utilisation_report
from creamline.store import Store

_SILOS = (
    ("silo-1", 10_000_000, 0, "raw_milk"),
    ("silo-2", 5_000_000, 0, "pasteurised_milk"),
    ("silo-3", 2_000_000, 0, "empty"),
    ("silo-4", 1_000_000, 960_000, "cream"),
    ("silo-5", 500_000, 0, "whey"),
)
# code, from_silo (None = intake fill), to_silo, volume_ml, day, final status
_TRANSFERS = (
    ("fill-1", None, "silo-1", 4_200_000, "2026-06-02", "completed"),
    ("move-1", "silo-1", "silo-2", 1_500_000, "2026-06-03", "completed"),
    ("move-2", "silo-1", "silo-2", 500_000, "2026-06-10", "completed"),
    ("move-3", "silo-2", "silo-1", 100_000, "2026-06-12", "planned"),
    ("move-4", "silo-2", "silo-1", 200_000, "2026-06-13", "cancelled"),
)
# code, silo, day, method, temperature_mdeg, hold_seconds, volume_ml, status path
_RUNS = (
    ("run-1", "silo-2", "2026-06-01", "htst", 72_400, 20, 1_500_000, ("running", "completed")),
    ("run-2", "silo-2", "2026-06-05", "htst", 73_000, 15, 500_000, ("running", "completed")),
    ("run-3", "silo-1", "2026-06-06", "batch", 63_500, 1900, 800_000, ("running", "completed")),
    ("run-4", "silo-1", "2026-06-07", "htst", 71_500, 20, 300_000, ("running", "diverted")),
    ("run-5", "silo-2", "2026-06-08", "thermisation", 57_000, 15, 200_000, ("failed",)),
    ("run-6", "silo-1", "2026-07-01", "htst", 72_500, 15, 4_000_000, ()),
)
_CULTURES = (
    ("culture-2", "2026-05-01", "2026-06-20", 5, None),
    ("culture-3", "2026-04-01", "2026-12-01", 7, "expired"),
)
_RENNET = (
    ("rennet-1", "2026-07-15", 4_000, 2000, None),
    ("rennet-2", "2026-12-01", 1_000, 1500, None),
    ("rennet-3", "2026-06-15", 500, 1000, "expired"),
)


def _scenario(seeded: Store) -> dict[str, object]:
    accepted_load(seeded)
    for code, capacity, current, contents in _SILOS:
        make(
            seeded,
            "silo",
            code,
            name=code,
            capacity_ml=capacity,
            current_ml=current,
            contents=contents,
        )
    seeded.move("silo", "silo-3", "cleaning")
    for code, source, dest, volume, day, status in _TRANSFERS:
        seed_transfer(
            seeded,
            code,
            from_silo=source,
            to_silo=dest,
            intake="load-001" if source is None else None,
            volume_ml=volume,
            transferred_on=day,
        )
        if status != "planned":
            seeded.move("silo_transfer", code, status)
    for code, silo, day, method, temp, hold, volume, path in _RUNS:
        seed_pasteurisation(
            seeded,
            code,
            silo=silo,
            run_on=day,
            method=method,
            temperature_mdeg=temp,
            hold_seconds=hold,
            volume_ml=volume,
        )
        for step in path:
            seeded.move("pasteurisation_run", code, step)
    seed_culture(seeded)
    seed_propagation(seeded, "prop-1")
    for code, received, expires, doses, status in _CULTURES:
        seed_culture(seeded, code, received_on=received, expires_on=expires, doses=doses)
        if status:
            seeded.move("starter_culture", code, status)
    for code, expires, remaining, strength, status in _RENNET:
        make(
            seeded,
            "rennet_lot",
            code,
            name=code,
            received_on="2026-06-01",
            expires_on=expires,
            remaining_ml=remaining,
            strength_imcu=strength,
        )
        if status:
            seeded.move("rennet_lot", code, status)
    return storage_utilisation_report(seeded, "2026-06")


def test_storage_utilisation_exact_figures(seeded: Store) -> None:
    report = _scenario(seeded)
    snap = report["snapshot"]  # type: ignore[assignment]
    assert (snap["capacity_ml"], snap["current_ml"], snap["headroom_ml"]) == (
        18_500_000,
        5_160_000,
        13_340_000,
    )
    assert snap["weighted_utilisation_bp"] == 2789 and snap["unavailable_capacity_bp"] == 1081
    assert snap["per_silo_utilisation_bp"]["mean"] == 3160
    assert snap["per_silo_utilisation_bp"]["median"] == 2200
    assert snap["near_full_codes"] == ["silo-4"] and snap["empty_codes"] == ["silo-3", "silo-5"]
    assert snap["contents_named_but_empty"] == ["silo-5"]
    assert snap["contents_empty_but_holding"] == []
    assert snap["by_contents"]["raw_milk"]["utilisation_bp"] == 2200
    assert snap["by_contents"]["cream"] == {
        "silos": 1,
        "capacity_ml": 1_000_000,
        "current_ml": 960_000,
        "utilisation_bp": 9600,
    }
    moves = report["transfers"]  # type: ignore[assignment]
    assert (moves["completed"], moves["planned_in_period"], moves["cancelled_in_period"]) == (
        3,
        1,
        1,
    )
    assert (moves["intake_fills"], moves["intake_fill_ml"], moves["distinct_intakes"]) == (
        1,
        4_200_000,
        1,
    )
    assert (moves["inter_silo_moves"], moves["inter_silo_ml"]) == (2, 2_000_000)
    assert moves["transfer_size_ml"]["mean"] == 2_066_666
    assert moves["transfer_size_ml"]["median"] == 1_500_000
    assert moves["per_silo"]["silo-1"] == {
        "in_ml": 4_200_000,
        "out_ml": 2_000_000,
        "net_ml": 2_200_000,
        "churn_bp_of_capacity": 6200,
    }
    assert moves["per_silo"]["silo-2"]["churn_bp_of_capacity"] == 4000
    assert moves["routes_by_volume"] == [
        {"route": "silo-1->silo-2", "transfers": 2, "volume_ml": 2_000_000}
    ]
    assert moves["ledger"]["silo-1"]["unexplained_delta_ml"] == 0
    assert moves["ledger"]["silo-4"] == {
        "recorded_ml": 960_000,
        "ledger_implied_ml": 0,
        "unexplained_delta_ml": 960_000,
    }
    assert moves["silos_with_unexplained_delta"] == ["silo-4"]
    assert moves["total_unexplained_delta_ml"] == 960_000
    past = report["pasteurisation"]  # type: ignore[assignment]
    assert past["by_status"] == {"completed": 3, "diverted": 1, "failed": 1}
    assert (past["completed_ml"], past["diverted_or_failed_ml"]) == (2_800_000, 500_000)
    assert past["loss_bp_of_terminal_ml"] == 1515 and past["mean_completed_run_ml"] == 933_333
    assert past["by_method"]["htst"]["volume_share_bp"] == 7143
    assert past["by_method"]["batch"]["volume_share_bp"] == 2857
    assert past["temperature_margin_mdeg"]["mean"] == 633
    assert past["temperature_margin_mdeg"]["median"] == 500
    assert past["hold_margin_seconds"]["mean"] == 35
    assert past["near_temperature_minimum_within_500mdeg"] == ["run-1", "run-3"]
    assert past["completed_ml_by_silo"] == {"silo-1": 800_000, "silo-2": 2_000_000}
    inputs = report["inputs"]  # type: ignore[assignment]
    assert inputs["cultures_by_status"] == {"active": 3, "expired": 1}
    assert inputs["active_culture_doses"] == 22
    assert inputs["cultures_expiring_within_30d_after_period_end"] == ["culture-1a", "culture-2"]
    assert inputs["doses_at_risk_within_30d"] == 13
    assert inputs["active_but_overdue_at_period_end"] == ["culture-2"]
    assert inputs["culture_shelf_life_days"]["mean"] == 104
    assert inputs["culture_shelf_life_days"]["median"] == 71
    assert inputs["active_culture_remaining_days"]["mean"] == 21
    assert inputs["active_culture_remaining_days"]["min"] == -10
    assert inputs["rennet_by_status"] == {"active": 2, "expired": 1}
    assert inputs["active_rennet_remaining_ml"] == 5_000
    assert inputs["active_rennet_strength_weighted_ml"] == 9_500
    assert inputs["rennet_expiring_within_30d_after_period_end"] == ["rennet-1"]
    assert (inputs["propagations_in_period"], inputs["doses_produced_in_period"]) == (1, 8)
    assert inputs["child_shelf_life_days"]["mean"] == 30
    assert report["time_weighted_utilisation_bp"] is None and report["spoilage_attribution"] is None


def test_storage_utilisation_empty_period(seeded: Store) -> None:
    empty = storage_utilisation_report(seeded, "2026-06")
    assert empty["snapshot"]["weighted_utilisation_bp"] is None  # type: ignore[index]
    assert empty["transfers"]["completed"] == 0  # type: ignore[index]
    assert empty["pasteurisation"]["loss_bp_of_terminal_ml"] is None  # type: ignore[index]


def test_storage_utilisation_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("storage").json("utilisation", "2026-06")
    assert result["period"] == "2026-06" and result["snapshot"]["silos"] == 0
