"""Operations flow: maintenance, downtime, CIP, alarms, boiler.

Operations reports state calibration, CIP validation,
chemical efficiency, downtime, and boiler registers as
separate views. This report states the plant cycle as
it moved in a period: maintenance due and done,
calibrations made, downtime started, CIP cycles run,
alarms raised, and boiler logs, each dated by its own
recorded date. No downtime end clock on an open event
is recorded: open duration is ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_operations_flow_sections import (
    cip_cells,
    downtime_cells,
    maintenance_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import period_bounds, previous_period

_OPERATIONS_FLOW_BASIS = {
    "maintenance": "tasks due and calibrations made in the period; cost over done tasks",
    "downtime": "started in the period; production lost as recorded, open events named",
    "cip_boiler": "cycles run, alarms raised, and boiler logs dated in the period",
    "previous": "the same due, started, and run derivations over the previous period",
}

_OPERATIONS_FLOW_GAPS = {
    "open_downtime_minutes": None,
    "maintenance_labour_minutes": None,
    "alarm_acknowledged_on": None,
}


def _operations_headline(
    tasks: list[Record], downtime: list[Record], period: str
) -> dict[str, int]:
    """Due and started totals for one period."""
    return {
        "tasks_due": len(in_period(tasks, "due_on", period)),
        "downtime_events": len(in_period(downtime, "started_on", period)),
        "production_lost_ml": sum(
            int(row["production_lost_ml"] or 0) for row in in_period(downtime, "started_on", period)
        ),
    }


def operations_flow_report(store: Store, period: str) -> dict[str, object]:
    """Maintenance, downtime, CIP, alarm, and boiler flow."""
    _operations_flow_start, operations_flow_end = period_bounds(period)
    tasks = store.all_records("maintenance_task")
    calibrations = store.all_records("calibration_record")
    downtime = store.all_records("equipment_downtime")
    cycles = store.all_records("cip_cycle")
    alarms = store.all_records("cip_alarm")
    boiler_logs = store.all_records("boiler_log")
    maintenance_section = maintenance_cells(
        in_period(tasks, "due_on", period),
        in_period(calibrations, "calibrated_on", period),
        operations_flow_end,
    )
    downtime_section = downtime_cells(in_period(downtime, "started_on", period))
    headline = _operations_headline(tasks, downtime, period)
    previous = _operations_headline(tasks, downtime, previous_period(period))
    operations_previous = previous_section(period, previous,
        lost_delta_ml=headline["production_lost_ml"] - previous["production_lost_ml"])  # fmt: skip
    operations_sections: dict[str, object] = {
        "maintenance": maintenance_section,
        "downtime": downtime_section,
        "cip_boiler": cip_cells(
            in_period(cycles, "cycle_on", period),
            in_period(alarms, "raised_on", period),
            in_period(boiler_logs, "logged_on", period),
        ),
        "cycle": {
            "tasks_due": maintenance_section["tasks"],
            "tasks_done": maintenance_section["done"],
            "downtime_events": downtime_section["downtime"],
            "production_lost_ml": downtime_section["production_lost_ml"],
        },
        "previous": operations_previous,
    }
    return analytics_report(
        period,
        _OPERATIONS_FLOW_BASIS,
        operations_sections,
        gaps=dict(_OPERATIONS_FLOW_GAPS),
    )
