"""Chemical efficiency analytics: doses, shrinkage, recovery, alarms."""

from __future__ import annotations

from conftest import MAKER, QA, SeedStore, make
from test_cip_validation import seed_alarm, seed_check, seed_lot, seed_reuse
from test_operations_plant import seed_dose, seed_plant

from creamline.domain_cip_analytics import chemical_efficiency_report


def _clear(seeded: SeedStore, code: str, cleared_on: str, *, acknowledge: bool = False) -> None:
    seeded.update("cip_alarm", code, action_taken="contained", cleared_on=cleared_on)
    if acknowledge:
        seeded.transition("cip_alarm", code, "acknowledged", QA)
    seeded.transition("cip_alarm", code, "cleared", MAKER)


def _chemical_scenario(seeded: SeedStore) -> None:
    seed_plant(seeded)
    make(seeded, "equipment", "vat-1", name="Vat 1", kind="vat")
    cycles = (
        ("cip-2", "vat-1", "2026-06-11"),
        ("cip-3", "past-1", "2026-06-12"),
        ("cip-may", "past-1", "2026-05-10"),
    )
    cycle_fields = dict(
        caustic_bp=200, temperature_mdeg=75000, duration_minutes=30, rinse_ph_centi=720
    )
    for code, equipment, on in cycles:
        make(seeded, "cip_cycle", code, equipment=equipment, cycle_on=on, **cycle_fields)
    lots = (
        ("caustic-1", {}),
        ("acid-1", dict(chemical="acid", quantity_ml=100_000, concentration_bp=4000)),
        ("sanitiser-1", dict(chemical="sanitiser", quantity_ml=50_000, concentration_bp=2000)),
    )
    for code, overrides in lots:
        seed_lot(seeded, code, **overrides)
    doses = (
        ("dose-1", {}),
        ("dose-2", dict(cip_cycle="cip-2", chemical_lot="acid-1", dosed_ml=25_000)),
        ("dose-3", dict(dosed_ml=10_000, solution_volume_ml=250_000)),
        ("dose-may", dict(cip_cycle="cip-may")),
        ("dose-void", dict(cip_cycle="cip-3")),
    )
    for code, overrides in doses:
        seed_dose(seeded, code, **overrides)
    seeded.move("chemical_dose", "dose-void", "void")
    checks = (
        (
            "check-early",
            dict(checked_on="2026-06-05", counted_ml=160_000, book_ml=160_000, variance_ml=0),
        ),
        ("check-1", {}),
        (
            "check-acid",
            dict(
                lot="acid-1",
                checked_on="2026-06-15",
                counted_ml=70_000,
                book_ml=80_000,
                variance_ml=-10_000,
            ),
        ),
        (
            "check-sanitiser",
            dict(
                lot="sanitiser-1",
                checked_on="2026-06-16",
                counted_ml=49_000,
                book_ml=50_000,
                variance_ml=-1000,
            ),
        ),
    )
    for code, overrides in checks:
        seed_check(seeded, code, **overrides)
    seed_reuse(seeded)
    seed_reuse(
        seeded,
        "reuse-2",
        equipment="vat-1",
        recorded_on="2026-06-03",
        recovered_ml=600_000,
        reused_ml=600_000,
        discharged_ml=0,
    )
    alarms = (
        ("alarm-1", {}, "2026-06-05", True),
        ("alarm-2", dict(raised_on="2026-06-03", severity="major"), "2026-06-04", False),
        (
            "alarm-3",
            dict(
                equipment="vat-1", raised_on="2026-06-04", alarm_type="rinse_ph", severity="minor"
            ),
            None,
            False,
        ),
        (
            "alarm-4",
            dict(equipment="vat-1", raised_on="2026-06-05", severity="major"),
            "2026-06-10",
            False,
        ),
        ("alarm-may", dict(raised_on="2026-05-30", severity="major"), "2026-06-01", False),
    )
    for code, overrides, cleared_on, acknowledge in alarms:
        seed_alarm(seeded, code, **overrides)
        if cleared_on:
            _clear(seeded, code, cleared_on, acknowledge=acknowledge)


def test_chemical_efficiency_doses_shrinkage_recovery_alarms(seeded: SeedStore) -> None:
    _chemical_scenario(seeded)
    report = chemical_efficiency_report(seeded, "2026-06")
    assert (report["cycles_in_period"], report["doses"], report["dosed_ml"]) == (3, 3, 55_000)
    assert report["active_chemical_ml"] == 25_000
    assert (report["dose_ml_per_cycle"], report["active_ml_per_cycle"]) == (27_500, 12_500)
    assert report["mean_achieved_deviation_bp"] == 0
    assert report["cost_cents_per_cycle"] is None
    assert "no lot price field" in str(report["basis"])
    assert report["doses_excluded_void_or_outside_period"] == 2
    caustic = report["by_chemical"]["caustic"]
    assert (caustic["doses"], caustic["cycles"], caustic["dosed_ml"]) == (2, 1, 30_000)
    assert (caustic["active_chemical_ml"], caustic["dose_ml_per_cycle"]) == (15_000, 30_000)
    acid = report["by_chemical"]["acid"]
    assert (acid["dosed_ml"], acid["active_chemical_ml"]) == (25_000, 10_000)
    assert report["by_equipment"]["past-1"]["active_ml_per_cycle"] == 15_000
    assert report["by_equipment"]["vat-1"]["dose_ml_per_cycle"] == 25_000
    shrinkage = report["shrinkage_by_lot"]
    assert [(row["lot"], row["shrinkage_bp"], row["shrinkage_ml"]) for row in shrinkage] == [
        ("acid-1", 1250, 10_000),
        ("caustic-1", 133, 2000),
    ]
    assert shrinkage[1]["checked_on"] == "2026-06-10"  # latest check, not the early one
    assert (shrinkage[0]["dosed_ml_in_period"], shrinkage[1]["dosed_ml_in_period"]) == (
        25_000,
        30_000,
    )
    assert report["checked_lots_not_dosed_in_period"] == ["sanitiser-1"]
    recovery = report["rinse_recovery_by_equipment"]
    assert [(row["equipment"], row["recovery_bp"]) for row in recovery] == [
        ("past-1", 7778),
        ("vat-1", 10000),
    ]
    assert (report["rinse_recovered_ml"], report["rinse_reused_ml"]) == (1_500_000, 1_300_000)
    assert report["rinse_recovery_bp"] == 8667
    alarms = report["alarms"]
    assert (alarms["alarms_raised"], alarms["alarms_cleared"], alarms["alarms_open"]) == (4, 3, 1)
    assert (alarms["mean_days_to_close"], alarms["median_days_to_close"]) == (3, 3)
    assert alarms["alarms_per_100_cycles_bp"] == 13333
    assert alarms["by_alarm_type"] == {"low_temperature": 3, "rinse_ph": 1}
    assert alarms["repeat_alarm_types"] == [
        {"alarm_type": "low_temperature", "alarms": 3, "share_bp": 7500}
    ]
    empty = chemical_efficiency_report(seeded, "2026-07")
    assert (empty["cycles_in_period"], empty["doses"], empty["dose_ml_per_cycle"]) == (0, 0, None)
    assert empty["alarms"]["alarms_per_100_cycles_bp"] is None
    assert empty["alarms"]["median_days_to_close"] is None
    assert empty["rinse_recovery_bp"] is None and empty["shrinkage_by_lot"] == []
