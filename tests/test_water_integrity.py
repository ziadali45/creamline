"""Water meter integrity: exact June cadence and reconciliation figures."""

from __future__ import annotations

from conftest import SeedStore, dist, section
from test_cip_validation import seed_reuse
from test_effluent import seed_balance
from test_environment_depth import seed_discharge, seed_reading

from creamline.domain_water_integrity import water_integrity_report


def _june_water(seeded: SeedStore) -> None:
    readings = [
        ("wm-main-may", "main", "2026-05-31", 10_000_000, 0),
        ("wm-main-7", "main", "2026-06-07", 10_700_000, 0),
        ("wm-main-14", "main", "2026-06-14", 11_500_000, 1),
        ("wm-main-21", "main", "2026-06-21", 11_500_000, 0),
        ("wm-main-30", "main", "2026-06-30", 12_400_000, 0),
        ("wm-boiler-5", "boiler", "2026-06-05", 800_000, 0),
        ("wm-boiler-12", "boiler", "2026-06-12", 950_000, 1),
        ("wm-boiler-19", "boiler", "2026-06-19", 1_100_000, 0),
        ("wm-yard-may", "yard", "2026-05-20", 500_000, 0),
        ("wm-yard-10", "yard", "2026-06-10", 650_000, 0),
        ("wm-yard-20", "yard", "2026-06-20", 650_000, 1),
        ("wm-old-void", "old", "2026-06-08", 100_000, 0),
    ]
    for code, meter, read_on, reading_ml, estimated in readings:
        seed_reading(
            seeded,
            code,
            meter=meter,
            read_on=read_on,
            reading_ml=reading_ml,
            estimated=estimated,
        )
    seeded.move("water_meter_reading", "wm-old-void", "void")
    seed_balance(
        seeded,
        "wb-2026-05",
        period="2026-05",
        intake_ml=2_800_000,
        process_ml=1_100_000,
        cip_ml=700_000,
        domestic_ml=140_000,
        effluent_ml=650_000,
        unaccounted_ml=210_000,
    )
    seed_balance(
        seeded,
        intake_ml=3_000_000,
        process_ml=1_200_000,
        cip_ml=750_000,
        domestic_ml=150_000,
        effluent_ml=700_000,
        unaccounted_ml=200_000,
    )
    seed_reuse(seeded)
    seed_reuse(
        seeded,
        "reuse-2",
        recorded_on="2026-06-09",
        recovered_ml=600_000,
        reused_ml=600_000,
        discharged_ml=0,
        turbidity_ntu=8,
    )
    seeded.move("rinse_water_reuse", "reuse-2", "reviewed")
    seed_reuse(
        seeded,
        "reuse-void",
        recorded_on="2026-06-16",
        recovered_ml=100_000,
        reused_ml=50_000,
        discharged_ml=50_000,
        turbidity_ntu=20,
    )
    seeded.move("rinse_water_reuse", "reuse-void", "void")
    discharges = [
        ("dis-jun-3", "2026-06-03", 300_000),
        ("dis-jun-10", "2026-06-10", 250_000),
        ("dis-jun-17", "2026-06-17", 100_000),
    ]
    for code, discharged_on, volume_ml in discharges:
        seed_discharge(seeded, code, discharged_on=discharged_on, volume_ml=volume_ml)


def _meter(report: dict[str, object], meter: str) -> dict[str, object]:
    meters = report["meters"]
    assert isinstance(meters, list)
    return next(row for row in meters if row["meter"] == meter)


def test_meter_cadence_estimation_and_staleness(seeded: SeedStore) -> None:
    _june_water(seeded)
    water_integrity_result = water_integrity_report(seeded, "2026-06")
    main = _meter(water_integrity_result, "main")
    assert main["readings"] == 4
    assert main["estimated_bp"] == 2500
    assert main["opening_on"] == "2026-05-31"
    assert main["opening_is_first_reading"] is False
    assert main["usage_ml"] == 2_400_000
    assert main["span_days"] == 30
    assert main["daily_usage_ml"] == 80_000
    assert main["interval_gap_days"] == dist(4, 30, 7, 7, 7, 9)
    assert main["zero_use_intervals"] == 1
    assert main["largest_interval"] == {
        "from_on": "2026-06-21",
        "to_on": "2026-06-30",
        "days": 9,
        "usage_ml": 900_000,
        "estimated": False,
    }
    assert main["readings_by_weekday"] == {"sunday": 3, "tuesday": 1}
    assert main["covers_period_end"] is True
    boiler = _meter(water_integrity_result, "boiler")
    assert boiler["opening_is_first_reading"] is True
    assert boiler["usage_ml"] == 300_000
    assert boiler["daily_usage_ml"] == 21_428
    assert boiler["estimated_bp"] == 3333
    assert boiler["stale_days_at_period_end"] == 11
    yard = _meter(water_integrity_result, "yard")
    assert yard["usage_ml"] == 150_000
    assert yard["span_days"] == 31
    assert yard["daily_usage_ml"] == 4838
    assert yard["estimated_bp"] == 5000
    integrity = section(water_integrity_result, "integrity")
    assert integrity["meters"] == 3
    assert integrity["readings"] == 9
    assert integrity["estimated_bp"] == 3333
    assert integrity["usage_ml"] == 2_850_000
    assert integrity["daily_usage_ml"] == dist(3, 106_266, 35_422, 21_428, 4838, 80_000)
    assert integrity["meters_without_opening"] == ["boiler"]
    assert integrity["meters_not_covering_period_end"] == ["boiler", "yard"]
    assert integrity["stale_days_at_period_end"] == dist(3, 21, 7, 10, 0, 11)
    assert integrity["zero_use_intervals"] == 2
    assert integrity["void_readings_in_period"] == 1
    assert integrity["period_days"] == 30


def test_balance_reconciliation_reuse_and_discharge(seeded: SeedStore) -> None:
    _june_water(seeded)
    water_integrity_result = water_integrity_report(seeded, "2026-06")
    reconciliation = section(water_integrity_result, "reconciliation")
    assert reconciliation["recorded"] is True
    assert reconciliation["identity_holds"] is True
    assert reconciliation["parts_total_ml"] == 3_000_000
    assert reconciliation["intake_less_meter_ml"] == 150_000
    assert reconciliation["meter_share_of_intake_bp"] == 9500
    assert reconciliation["unaccounted_bp"] == 667
    assert reconciliation["part_shares_bp"] == {
        "process_ml": 4000,
        "cip_ml": 2500,
        "domestic_ml": 500,
        "effluent_ml": 2333,
        "unaccounted_ml": 667,
    }
    reuse = section(water_integrity_result, "reuse")
    assert reuse["records"] == 2
    assert reuse["recovered_ml"] == 1_500_000
    assert reuse["reused_ml"] == 1_300_000
    assert reuse["unaccounted_ml"] == 50_000
    assert reuse["reuse_bp"] == 8667
    assert reuse["turbidity_ntu"] == dist(2, 20, 10, 10, 8, 12)
    assert reuse["by_status"] == {"logged": 1, "reviewed": 1}
    assert reuse["by_equipment"]["past-1"]["reuse_bp"] == 8667
    discharge = section(water_integrity_result, "discharge")
    assert discharge["discharge_days"] == 3
    assert discharge["volume_ml"] == 650_000
    assert discharge["daily_volume_ml"] == dist(3, 650_000, 216_666, 250_000, 100_000, 300_000)
    assert discharge["discharge_less_balance_ml"] == -50_000
    assert discharge["discharge_share_of_balance_bp"] == 9286
    assert discharge["by_weekday"] == {"wednesday": 3}


def test_previous_period_and_gaps_are_stated(seeded: SeedStore) -> None:
    _june_water(seeded)
    water_integrity_result = water_integrity_report(seeded, "2026-06")
    assert section(water_integrity_result, "previous") == {
        "period": "2026-05",
        "meters": 2,
        "readings": 2,
        "estimated_readings": 0,
        "usage_ml": 0,
        "usage_delta_ml": 2_850_000,
        "readings_delta": 7,
        "balance_recorded": True,
        "balance_intake_ml": 2_800_000,
        "balance_unaccounted_ml": 210_000,
        "intake_delta_ml": 200_000,
    }
    assert water_integrity_result["gaps"] == {
        "meter_register_maximum_ml": None,
        "rollover_count": None,
        "reader_identity": None,
        "reading_time_of_day": None,
        "estimated_usage_ml": None,
    }
    basis = water_integrity_result["basis"]
    assert isinstance(basis, dict)
    assert "never netted" in str(basis["reuse_discharge"])
