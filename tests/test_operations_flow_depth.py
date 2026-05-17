"""Operations flow depth: boiler, alarm, calibration cells."""

from __future__ import annotations

from conftest import MAKER, QA, SeedStore, make, section
from test_cip_validation import seed_alarm
from test_operations import seed_calibration, seed_maintenance
from test_operations_flow import _operations_scenario
from test_operations_plant import seed_downtime

from creamline.domain_operations_flow import operations_flow_report


def _plant_depth_scenario(seeded: SeedStore) -> None:
    _operations_scenario(seeded)
    make(seeded, "equipment", "boiler-1", name="Boiler 1", kind="boiler")
    seeded.make(
        "boiler_log",
        "blog-1",
        equipment="boiler-1",
        logged_on="2026-06-10",
        pressure_kpa=800,
        water_level_bp=5500,
        blowdown_minutes=5,
        treatment_ml=250,
    )
    seeded.make(
        "boiler_log",
        "blog-2",
        equipment="boiler-1",
        logged_on="2026-06-11",
        pressure_kpa=900,
        water_level_bp=5200,
        blowdown_minutes=7,
        treatment_ml=300,
    )
    seed_alarm(seeded, "alarm-1", raised_on="2026-06-02")
    seeded.update(
        "cip_alarm",
        "alarm-1",
        action_taken="steam trap replaced",
        cleared_on="2026-06-02",
    )
    seeded.transition("cip_alarm", "alarm-1", "acknowledged", QA)
    seeded.transition("cip_alarm", "alarm-1", "cleared", MAKER)
    seed_alarm(
        seeded,
        "alarm-2",
        raised_on="2026-06-20",
        raised_at="14:30",
        alarm_type="low_concentration",
        severity="major",
    )
    seed_calibration(
        seeded,
        "cal-2",
        calibrated_on="2026-06-15",
        due_on="2026-12-15",
        result="adjusted",
        certificate_reference="CAL-200",
    )
    seed_maintenance(
        seeded,
        "task-3",
        task_type="calibrate",
        due_on="2026-06-25",
        interval_days=90,
    )
    seeded.update(
        "maintenance_task",
        "task-3",
        done_on="2026-06-25",
        cost_cents=12_500,
    )
    seeded.move("maintenance_task", "task-3", "done")
    seed_downtime(
        seeded,
        "down-2",
        equipment="boiler-1",
        started_on="2026-06-18",
        started_at="08:00",
        cause="planned_maintenance",
        production_lost_ml=50_000,
    )


def test_operations_boiler_and_alarm_cells(seeded: SeedStore) -> None:
    _plant_depth_scenario(seeded)
    operations_depth_result = operations_flow_report(seeded, "2026-06")
    cip = section(operations_depth_result, "cip_boiler")
    assert cip["boiler_logs"] == 2
    assert cip["pressure_kpa"] == {
        "count": 2,
        "total": 1_700,
        "mean": 850,
        "median": 850,
        "min": 800,
        "max": 900,
    }
    assert cip["blowdown_minutes"] == 12
    assert cip["treatment_ml"] == 550
    assert cip["alarms"] == 2
    assert cip["alarms_by_status"] == {"cleared": 1, "raised": 1}
    assert cip["alarms_by_type"] == {"low_concentration": 1, "low_temperature": 1}
    assert cip["alarms_by_severity"] == {"critical": 1, "major": 1}
    assert cip["cleared_bp"] == 5000


def test_operations_maintenance_depth_cells(seeded: SeedStore) -> None:
    _plant_depth_scenario(seeded)
    operations_maintenance_result = operations_flow_report(seeded, "2026-06")
    maintenance = section(operations_maintenance_result, "maintenance")
    assert maintenance["tasks"] == 3
    assert maintenance["done"] == 2
    assert maintenance["done_bp"] == 6667
    assert maintenance["cost_cents"] == 17_000
    assert maintenance["tasks_by_type"] == {
        "calibrate": 1,
        "inspect": 1,
        "repair": 1,
    }
    assert maintenance["calibrations"] == 2
    assert maintenance["calibrations_by_result"] == {
        "adjusted": 1,
        "pass": 1,
    }
    assert maintenance["interval_days"]["total"] == 120
    downtime = section(operations_maintenance_result, "downtime")
    assert downtime["downtime"] == 2
    assert downtime["by_cause"] == {"breakdown": 1, "planned_maintenance": 1}
    assert downtime["production_lost_ml"] == 300_000
    assert downtime["open_codes"] == ["down-1", "down-2"]
    cycle = section(operations_maintenance_result, "cycle")
    assert cycle["tasks_due"] == 3
    assert cycle["tasks_done"] == 2
    assert cycle["downtime_events"] == 2
