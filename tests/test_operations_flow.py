"""Operations flow: exact maintenance, downtime, CIP figures."""

from __future__ import annotations

from conftest import QA, Cli, SeedStore, section
from test_operations import seed_calibration, seed_cycle, seed_maintenance
from test_operations_plant import seed_downtime, seed_plant

from creamline.domain_operations_flow import operations_flow_report


def _operations_scenario(seeded: SeedStore) -> None:
    seed_plant(seeded)
    seed_maintenance(seeded, "task-1", due_on="2026-06-10", interval_days=30)
    seeded.update("maintenance_task", "task-1", done_on="2026-06-10", cost_cents=4_500)
    seeded.move("maintenance_task", "task-1", "done")
    seed_maintenance(
        seeded,
        "task-2",
        task_type="repair",
        due_on="2026-06-20",
        interval_days=0,
    )
    seed_calibration(
        seeded,
        "cal-1",
        calibrated_on="2026-06-05",
        due_on="2026-12-05",
        result="pass",
    )
    seed_downtime(seeded, "down-1", started_on="2026-06-10", production_lost_ml=250_000)
    seed_cycle(seeded, "cip-2", cycle_on="2026-06-12")
    seeded.move("cip_cycle", "cip-2", "verified", actor=QA)


def test_operations_flow_figures(seeded: SeedStore) -> None:
    _operations_scenario(seeded)
    operations_result = operations_flow_report(seeded, "2026-06")
    maintenance = section(operations_result, "maintenance")
    assert maintenance["tasks"] == 2
    assert maintenance["done"] == 1
    assert maintenance["done_bp"] == 5000
    assert maintenance["cost_cents"] == 4_500
    assert maintenance["overdue_codes"] == ["task-2"]
    assert maintenance["calibrations"] == 1
    downtime = section(operations_result, "downtime")
    assert downtime["downtime"] == 1
    assert downtime["production_lost_ml"] == 250_000
    assert downtime["open_codes"] == ["down-1"]
    cip = section(operations_result, "cip_boiler")
    assert cip["cycles"] == 2
    assert cip["verified_bp"] == 5000
    gaps = section(operations_result, "gaps")
    assert gaps["open_downtime_minutes"] is None


def test_operations_flow_depth(seeded: SeedStore) -> None:
    _operations_scenario(seeded)
    operations_depth_result = operations_flow_report(seeded, "2026-06")
    maintenance = section(operations_depth_result, "maintenance")
    assert maintenance["tasks_by_type"] == {"inspect": 1, "repair": 1}
    assert maintenance["calibrations_by_result"] == {"pass": 1}
    downtime = section(operations_depth_result, "downtime")
    assert downtime["by_cause"] == {"breakdown": 1}
    assert downtime["by_equipment"] == {"past-1": {"events": 1, "production_lost_ml": 250_000}}
    cip = section(operations_depth_result, "cip_boiler")
    assert cip["cycles_by_equipment"] == {"past-1": 2}
    assert cip["duration_minutes"]["total"] == 60
    previous = section(operations_depth_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["lost_delta_ml"] == 250_000


def test_operations_flow_empty_and_basis(seeded: SeedStore) -> None:
    operations_empty_result = operations_flow_report(seeded, "2026-06")
    maintenance = section(operations_empty_result, "maintenance")
    assert maintenance["tasks"] == 0
    assert maintenance["done_bp"] is None
    downtime = section(operations_empty_result, "downtime")
    assert downtime["downtime"] == 0
    assert downtime["production_lost_ml"] == 0
    cip = section(operations_empty_result, "cip_boiler")
    assert cip["cycles"] == 0
    assert cip["verified_bp"] is None
    assert cip["cleared_bp"] is None
    basis = section(operations_empty_result, "basis")
    assert "tasks due" in str(basis["maintenance"])
    assert "started in the period" in str(basis["downtime"])


def test_operations_flow_previous_period(seeded: SeedStore) -> None:
    _operations_scenario(seeded)
    operations_previous_result = operations_flow_report(seeded, "2026-07")
    previous = section(operations_previous_result, "previous")
    assert previous["period"] == "2026-06"
    assert previous["tasks_due"] == 2
    assert previous["downtime_events"] == 1
    assert previous["production_lost_ml"] == 250_000
    assert previous["lost_delta_ml"] == -250_000


def test_operations_flow_cli(cli_admin: Cli) -> None:
    operations = cli_admin.group("operations")
    report = operations.json("operations-flow", "2026-06")
    assert report["maintenance"]["tasks"] == 0
    assert report["downtime"]["downtime"] == 0
    assert report["cip_boiler"]["cycles"] == 0
