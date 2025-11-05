"""Waste/carbon/spill analytics: exact diversion, cost, concentration."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses
from test_environment import seed_carbon, seed_collection, seed_stream
from test_environment_depth import seed_spill

from creamline.domain_waste_carbon_analytics import waste_carbon_report

# code, destination, contractor (None = unstated, glass never collected)
_STREAMS = (
    ("cardboard", "recycling", "GreenHaul"),
    ("general", "landfill", "GreenHaul"),
    ("whey-feed", "animal_feed", "FarmCollect"),
    ("chemical", "hazardous", "HazAway"),
    ("glass", "recycling", None),
)
# code, stream, collected_on, grams, cost_cents, transfer_note
_COLLECTIONS = (
    ("c-may-a", "cardboard", "2026-05-06", 20_000, 600, "TN-0"),
    ("c-may-b", "general", "2026-05-20", 20_000, 4_000, "TN-00"),
    ("c1", "cardboard", "2026-06-02", 40_000, 1_200, "TN-1"),
    ("c2", "cardboard", "2026-06-09", 30_000, 900, "TN-2"),
    ("c3", "cardboard", "2026-06-23", 50_000, 2_000, None),
    ("c4", "general", "2026-06-05", 10_000, 3_000, "TN-3"),
    ("c5", "general", "2026-06-19", 20_000, 5_000, "TN-4"),
    ("c6", "whey-feed", "2026-06-10", 60_000, 0, "TN-5"),
    ("c7", "chemical", "2026-06-15", 5_000, 8_000, None),
    ("c8", "cardboard", "2026-06-12", 999_000, 9_999, "TN-8"),
)
# code, period, scope, source, kg_co2e, void
_CARBON = (
    ("k-may-a", "2026-05", "scope_1", "gas", 1_000, False),
    ("k-may-b", "2026-05", "scope_2", "electricity", 900, False),
    ("k-may-c", "2026-05", "scope_3", "milk_supply", 3_800, False),
    ("k1", "2026-06", "scope_1", "gas", 1_200, False),
    ("k2", "2026-06", "scope_1", "diesel", 300, False),
    ("k3", "2026-06", "scope_2", "electricity", 800, False),
    ("k4", "2026-06", "scope_3", "milk_supply", 4_000, False),
    ("k5", "2026-06", "scope_3", "transport", 500, False),
    ("k6", "2026-06", "scope_3", "milk_supply", 1_000, False),
    ("k7", "2026-06", "scope_1", "refrigerant", 0, False),
    ("k8", "2026-06", "scope_2", "electricity", 9_999, True),
)
# code, occurred_on, substance, ml, location, drain, notified, cost, end status
_SPILLS = (
    ("s0", "2026-05-10", "acid", 4_000, "vat hall", 0, 0, 2_000, "reported"),
    ("s1", "2026-06-03", "caustic soda", 5_000, "CIP room", 1, 1, 12_000, "closed"),
    ("s2", "2026-06-11", "caustic soda", 3_000, "CIP room", 1, 0, 4_000, "contained"),
    ("s3", "2026-06-20", "acid", 2_000, "vat hall", 0, 1, 0, "closed"),
    ("s4", "2026-06-25", "caustic soda", 1_000, "CIP room", 0, 0, 1_500, "reported"),
)


def seed_waste_carbon(seeded: SeedStore) -> None:
    for code, destination, contractor in _STREAMS:
        seed_stream(seeded, code, destination)
        if contractor:
            seeded.update("waste_stream", code, contractor=contractor)
    for code, stream, on, grams, cost, note in _COLLECTIONS:
        seed_collection(
            seeded, code, stream=stream, collected_on=on,
            weight_grams=grams, cost_cents=cost, transfer_note=note,
        )  # fmt: skip
    seeded.move("waste_collection", "c8", "void")
    for code, period, scope, source, kg, void in _CARBON:
        seed_carbon(seeded, code, period=period, scope=scope, source=source, kg_co2e=kg)
        if void:
            seeded.move("carbon_record", code, "void")
    for code, on, substance, ml, location, drain, notified, cost, status in _SPILLS:
        seed_spill(
            seeded, code, occurred_on=on, substance=substance, volume_ml=ml,
            location=location, reached_drain=drain, authority_notified=notified,
            cleanup_cost_cents=cost,
        )  # fmt: skip
        if status in ("contained", "closed"):
            seeded.move("chemical_spill", code, "contained")
        if status == "closed":
            seeded.move("chemical_spill", code, "closed")


def test_waste_diversion_cost_and_cadence(seeded: SeedStore) -> None:
    seed_waste_carbon(seeded)
    waste = waste_carbon_report(seeded, "2026-06")["waste"]
    assert isinstance(waste, dict)
    assert waste["collections"] == 7 and waste["void"] == 1
    assert waste["weight_grams"] == {
        "count": 7, "total": 215_000, "mean": 30_714,
        "median": 30_000, "min": 5_000, "max": 60_000,
    }  # fmt: skip
    assert waste["cost_cents"]["total"] == 20_100  # type: ignore[index]
    assert waste["cents_per_kg"] == 93
    assert waste["diversion_bp"] == 8605  # 185 kg of 215 kg not landfilled
    assert waste["landfill_share_bp"] == 1395
    assert waste["hazardous_share_bp"] == 233
    assert waste["destinations_without_collections"] == ["composting"]
    assert waste["by_destination"]["recycling"] == {  # type: ignore[index]
        "collections": 3, "grams": 120_000, "grams_share_bp": 5581,
        "cost_cents": 4_100, "cost_share_bp": 2040, "cents_per_kg": 34,
    }  # fmt: skip
    assert waste["by_destination"]["landfill"]["cents_per_kg"] == 266  # type: ignore[index]
    assert waste["by_destination"]["hazardous"]["cents_per_kg"] == 1600  # type: ignore[index]
    cardboard = waste["by_stream"]["cardboard"]  # type: ignore[index]
    assert cardboard["gap_days"] == {
        "count": 2, "total": 21, "mean": 10, "median": 10, "min": 7, "max": 14,
    }  # fmt: skip
    assert cardboard["days_since_last"] == 7
    assert cardboard["missing_transfer_notes"] == ["c3"]
    assert waste["by_stream"]["whey-feed"]["days_since_last"] == 20  # type: ignore[index]
    assert waste["streams_without_collections"] == ["glass"]
    assert waste["top_contractor"] == {"name": "GreenHaul", "grams": 150_000, "share_bp": 6977}
    assert waste["by_contractor"]["GreenHaul"]["cents_per_kg"] == 80  # type: ignore[index]
    assert waste["missing_transfer_notes"] == {
        "collections": ["c3", "c7"], "grams_share_bp": 2558,
    }  # fmt: skip
    assert waste["zero_cost_collections"] == ["c6"]
    assert waste["collection_days"] == {
        "active_days": 7, "busiest_day": "2026-06-02", "busiest_collections": 1,
    }  # fmt: skip
    assert waste["previous"] == {
        "period": "2026-05", "collections": 2, "grams": 40_000,
        "grams_delta_bp": 43_750, "cost_cents": 4_600, "diversion_bp": 5000,
    }  # fmt: skip
    assert waste["dry_weight_diversion_bp"] is None
    assert waste["contractor_distance"] is None


def test_carbon_concentration_and_unrecorded_cells(seeded: SeedStore) -> None:
    seed_waste_carbon(seeded)
    carbon = waste_carbon_report(seeded, "2026-06")["carbon"]
    assert isinstance(carbon, dict)
    assert carbon["records"] == 7 and carbon["void"] == 1
    assert carbon["total_kg_co2e"] == 7_800
    assert carbon["by_scope"] == {
        "scope_1": {"kg_co2e": 1_500, "share_bp": 1923},
        "scope_2": {"kg_co2e": 800, "share_bp": 1026},
        "scope_3": {"kg_co2e": 5_500, "share_bp": 7051},
    }  # fmt: skip
    assert carbon["by_source"]["milk_supply"] == {"kg_co2e": 5_000, "share_bp": 6410}  # type: ignore[index]
    assert carbon["by_source"]["refrigerant"] == {"kg_co2e": 0, "share_bp": 0}  # type: ignore[index]
    assert carbon["scope_1_and_2_share_bp"] == 2949
    assert carbon["top_source"] == {"name": "milk_supply", "kg_co2e": 5_000, "share_bp": 6410}
    assert carbon["largest_record_share_bp"] == 5128
    assert carbon["zero_kg_records"] == ["k7"]
    assert carbon["duplicate_cells"] == {"scope_3/milk_supply": ["k4", "k6"]}
    assert carbon["scopes_without_records"] == []
    assert carbon["sources_without_records"] == ["packaging", "other"]
    assert carbon["previous"] == {
        "period": "2026-05", "total_kg_co2e": 5_700, "total_delta_bp": 3684,
        "by_scope_delta_kg": {"scope_1": 500, "scope_2": -100, "scope_3": 1_700},
    }  # fmt: skip
    assert carbon["emission_factor_provenance"] is None


def test_spill_notification_and_open_ageing(seeded: SeedStore) -> None:
    seed_waste_carbon(seeded)
    spills = waste_carbon_report(seeded, "2026-06")["spills"]
    assert isinstance(spills, dict)
    assert spills["spills"] == 4
    assert spills["by_status"] == {"closed": 2, "contained": 1, "reported": 1}
    assert spills["volume_ml"] == {
        "count": 4, "total": 11_000, "mean": 2_750,
        "median": 2_500, "min": 1_000, "max": 5_000,
    }  # fmt: skip
    assert spills["cleanup_cost_cents"]["total"] == 17_500  # type: ignore[index]
    assert spills["cleanup_cents_per_litre"] == 1590
    assert spills["reached_drain"] == ["s1", "s2"]
    assert spills["drain_not_notified"] == ["s2"]
    assert spills["notified_without_drain"] == ["s3"]
    assert spills["repeat_locations"] == {"CIP room": 3}
    assert spills["volume_by_substance_ml"] == {"acid": 2_000, "caustic soda": 9_000}
    assert spills["top_substance_share_bp"] == 8182
    assert spills["zero_cost_closed"] == ["s3"]
    assert spills["open_at_period_end"] == {
        "spills": ["s0", "s2", "s4"],
        "age_days": {"count": 3, "total": 75, "mean": 25, "median": 19, "min": 5, "max": 51},
        "over_30_days": ["s0"],
    }  # fmt: skip
    assert spills["previous"] == {
        "period": "2026-05", "spills": 1, "volume_ml": 4_000, "volume_delta_bp": 17_500,
    }  # fmt: skip
    assert spills["closure_lag_days"] is None


def test_empty_period_and_invalid_period(seeded: SeedStore) -> None:
    report = waste_carbon_report(seeded, "2026-06")
    waste, carbon, spills = report["waste"], report["carbon"], report["spills"]
    assert isinstance(waste, dict) and isinstance(carbon, dict) and isinstance(spills, dict)
    assert waste["collections"] == 0 and waste["diversion_bp"] is None
    assert waste["top_contractor"] is None and waste["cents_per_kg"] is None
    assert carbon["total_kg_co2e"] == 0 and carbon["top_source"] is None
    assert carbon["scopes_without_records"] == ["scope_1", "scope_2", "scope_3"]
    assert spills["spills"] == 0 and spills["cleanup_cents_per_litre"] is None
    with refuses("invalid_period"):
        waste_carbon_report(seeded, "2026-13")


def test_waste_carbon_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("environment").json("waste-carbon", "2026-06")
    assert result["period"] == "2026-06"
    assert result["waste"]["collections"] == 0
