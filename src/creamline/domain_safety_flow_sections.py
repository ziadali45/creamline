"""Cell builders for safety flow reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, ratio_bp_or_none
from creamline.units import date_of


def _safety_int(row: Record, field: str) -> int:
    return int(row[field] or 0)


def action_cells(actions: list[Record], end: date) -> dict[str, object]:
    """Corrective actions opened in the period."""
    completed = [row for row in actions if row["status"] in ("completed", "verified")]
    return {
        "actions": len(actions),
        "by_status": count_by(actions, "status"),
        "by_severity": count_by(actions, "severity"),
        "by_source": count_by(actions, "source_type"),
        "by_owner": count_by(actions, "owner"),
        "completed": len(completed),
        "completed_bp": ratio_bp_or_none(len(completed), len(actions)),
        "lead_days": distribution(
            (done - opened).days
            for row in completed
            if (opened := date_of(row.get("opened_on"))) is not None
            and (done := date_of(row.get("completed_on"))) is not None
        ),
        "overdue_open_codes": sorted(
            str(row["code"])
            for row in actions
            if row["status"] in ("open", "in_progress", "reopened")
            and (due := date_of(row.get("due_on"))) is not None
            and due < end
        ),
        "window_days": distribution(
            (due - opened).days
            for row in actions
            if (opened := date_of(row.get("opened_on"))) is not None
            and (due := date_of(row.get("due_on"))) is not None
        ),
    }


def hygiene_cells(
    swabs: list[Record],
    changeovers: list[Record],
    pest_visits: list[Record],
) -> dict[str, object]:
    """ATP swabs, allergen changeovers, and pest visits."""
    failed = [row for row in swabs if not row["passed"]]
    return {
        "swabs": len(swabs),
        "swabs_by_status": count_by(swabs, "status"),
        "passed": len(swabs) - len(failed),
        "failed": len(failed),
        "pass_bp": ratio_bp_or_none(len(swabs) - len(failed), len(swabs)),
        "rlu": distribution(_safety_int(row, "rlu") for row in swabs),
        "failed_codes": sorted(str(row["code"]) for row in failed),
        "changeovers": len(changeovers),
        "changeovers_by_status": count_by(changeovers, "status"),
        "changeovers_by_allergen": count_by(changeovers, "allergen"),
        "changeovers_by_method": count_by(changeovers, "method"),
        "pest_visits": len(pest_visits),
        "pest_by_area": count_by(pest_visits, "area"),
        "stations_checked": sum(_safety_int(row, "bait_stations_checked") for row in pest_visits),
        "stations_total": sum(_safety_int(row, "bait_stations_total") for row in pest_visits),
        "station_cover_bp": ratio_bp_or_none(
            sum(_safety_int(row, "bait_stations_checked") for row in pest_visits),
            sum(_safety_int(row, "bait_stations_total") for row in pest_visits),
        ),
        "findings": sum(_safety_int(row, "findings") for row in pest_visits),
    }


def recall_cells(
    recalls: list[Record],
    drills: list[Record],
    checks: list[Record],
) -> dict[str, object]:
    """Recall cases, drills, and HACCP checks dated in the period."""
    completed_drills = [row for row in drills if row["status"] == "completed"]
    done_checks = [row for row in checks if row["status"] == "done"]
    return {
        "recalls": len(recalls),
        "recalls_by_status": count_by(recalls, "status"),
        "recalls_by_severity": count_by(recalls, "severity"),
        "drills": len(drills),
        "drills_by_status": count_by(drills, "status"),
        "drill_minutes": distribution(
            _safety_int(row, "actual_minutes") for row in completed_drills
        ),
        "lots_traced": sum(_safety_int(row, "lots_traced") for row in completed_drills),
        "lots_in_scope": sum(_safety_int(row, "lots_in_scope") for row in completed_drills),
        "trace_bp": ratio_bp_or_none(
            sum(_safety_int(row, "lots_traced") for row in completed_drills),
            sum(_safety_int(row, "lots_in_scope") for row in completed_drills),
        ),
        "customers_contacted": sum(
            _safety_int(row, "customers_contacted") for row in completed_drills
        ),
        "checks": len(checks),
        "checks_by_status": count_by(checks, "status"),
        "checks_by_area": count_by(checks, "area"),
        "checks_done_bp": ratio_bp_or_none(len(done_checks), len(checks)),
    }
