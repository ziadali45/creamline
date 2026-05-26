"""Cell builders for operations flow reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import date_of, int_field


def maintenance_cells(
    tasks: list[Record],
    calibrations: list[Record],
    end: date,
) -> dict[str, object]:
    """Maintenance tasks due and calibrations made in the period."""
    done = [row for row in tasks if row["status"] == "done"]
    return {
        "tasks": len(tasks),
        "tasks_by_status": count_by(tasks, "status"),
        "tasks_by_type": count_by(tasks, "task_type"),
        "tasks_by_equipment": count_by(tasks, "equipment"),
        "done": len(done),
        "done_bp": ratio_bp_or_none(len(done), len(tasks)),
        "cost_cents": total_of(done, "cost_cents"),
        "overdue_codes": sorted(
            str(row["code"])
            for row in tasks
            if row["status"] == "pending"
            and (due := date_of(row.get("due_on"))) is not None
            and due < end
        ),
        "interval_days": distribution(int_field(row, "interval_days") for row in tasks),
        "calibrations": len(calibrations),
        "calibrations_by_status": count_by(calibrations, "status"),
        "calibrations_by_result": count_by(calibrations, "result"),
        "calibrations_by_equipment": count_by(calibrations, "equipment"),
        "calibration_window_days": distribution(
            (due - calibrated).days
            for row in calibrations
            if (calibrated := date_of(row.get("calibrated_on"))) is not None
            and (due := date_of(row.get("due_on"))) is not None
        ),
    }


def downtime_cells(downtime: list[Record]) -> dict[str, object]:
    """Equipment downtime started in the period."""
    return {
        "downtime": len(downtime),
        "by_status": count_by(downtime, "status"),
        "by_cause": count_by(downtime, "cause"),
        "by_equipment": {
            equipment: {
                "events": len(group),
                "production_lost_ml": total_of(group, "production_lost_ml"),
            }
            for equipment, group in sorted(grouped_by(downtime, "equipment").items())
        },
        "production_lost_ml": total_of(downtime, "production_lost_ml"),
        "lost_distribution_ml": distribution(
            int_field(row, "production_lost_ml") for row in downtime
        ),
        "open_codes": sorted(str(row["code"]) for row in downtime if row["status"] == "open"),
        "closed": sum(1 for row in downtime if row["status"] == "closed"),
    }


def cip_cells(
    cycles: list[Record],
    alarms: list[Record],
    boiler_logs: list[Record],
) -> dict[str, object]:
    """CIP cycles, alarms, and boiler logs dated in the period."""
    verified = [row for row in cycles if row["status"] == "verified"]
    cleared = [row for row in alarms if row["status"] == "cleared"]
    return {
        "cycles": len(cycles),
        "cycles_by_status": count_by(cycles, "status"),
        "cycles_by_equipment": count_by(cycles, "equipment"),
        "verified_bp": ratio_bp_or_none(len(verified), len(cycles)),
        "duration_minutes": distribution(int_field(row, "duration_minutes") for row in cycles),
        "caustic_bp": distribution(int_field(row, "caustic_bp") for row in cycles),
        "temperature_mdeg": distribution(int_field(row, "temperature_mdeg") for row in cycles),
        "alarms": len(alarms),
        "alarms_by_status": count_by(alarms, "status"),
        "alarms_by_type": count_by(alarms, "alarm_type"),
        "alarms_by_severity": count_by(alarms, "severity"),
        "cleared_bp": ratio_bp_or_none(len(cleared), len(alarms)),
        "boiler_logs": len(boiler_logs),
        "pressure_kpa": distribution(int_field(row, "pressure_kpa") for row in boiler_logs),
        "blowdown_minutes": total_of(boiler_logs, "blowdown_minutes"),
        "treatment_ml": total_of(boiler_logs, "treatment_ml"),
    }
