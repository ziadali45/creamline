"""CIP validation reports: pass rates, alarms, stock, water reuse.

Read side of domain_cip_validation; recipes and lots are scanned
once and joined in memory, failures are recomputed from the recipe
bands so a report can never disagree with the validator.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from creamline.declarations import Record
from creamline.domain_cip_validation import validation_failures
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    grouped_by,
    latest_by,
    period_report,
    period_rows,
    pick,
    ranked_by,
    records_by_code,
    sorted_by,
    sum_by,
)
from creamline.units import date_of, ratio_bp

_PREFIXES = {
    "concentration": "concentration",
    "temperature": "temperature",
    "contact": "contact",
    "rinse pH": "rinse_ph",
}


def pass_cell(group: list[Record]) -> dict[str, int]:
    """Runs/passed/pass-rate for one group of validation runs."""
    passed = sum(1 for row in group if row["passed"])
    rate = ratio_bp(passed, len(group)) if group else 0
    return {"runs": len(group), "passed": passed, "pass_rate_bp": rate}


def grouped_pass_rates(
    rows: list[Record], key: str | Callable[[Record], str]
) -> dict[str, dict[str, int]]:
    """Pass cells keyed by one run field or derivation, name-sorted."""
    groups = grouped_by(rows, key)
    return {name: pass_cell(groups[name]) for name in sorted(groups)}


def failure_modes(recipe: Record, run: Record) -> list[str]:
    """Named failure modes of one run, from the validator's verdicts."""
    verdicts = validation_failures(recipe, run)
    return [
        mode
        for prefix, mode in _PREFIXES.items()
        if any(text.startswith(prefix) for text in verdicts)
    ]


def reuse_cell(group: list[Record]) -> dict[str, int]:
    """Recovered/reused/discharged accounting for rinse-reuse rows."""
    cip_totals = {
        field: sum(int(row[field] or 0) for row in group)
        for field in ("recovered_ml", "reused_ml", "discharged_ml")
    }
    unaccounted = cip_totals["recovered_ml"] - cip_totals["reused_ml"] - cip_totals["discharged_ml"]
    return {"records": len(group), **cip_totals, "unaccounted_ml": unaccounted}


def validation_report(store: Store, period: str) -> dict[str, object]:
    """Validation runs in a period by circuit, with named failures."""
    recipes = records_by_code(store, "cip_recipe")
    runs = period_rows(store, "cip_validation_run", "run_on", period, exclude_statuses=("void",))

    def circuit_of(row: Record) -> str:
        recipe = recipes.get(str(row["recipe"]))
        return str(recipe["circuit"]) if recipe else "unknown"

    circuits = grouped_pass_rates(runs, circuit_of)
    failed: list[dict[str, object]] = [
        {
            **pick(row, "code", "recipe", "equipment", "run_on", "operator"),
            "circuit": circuit_of(row),
            "failures": validation_failures(recipes[str(row["recipe"])], row),
        }
        for row in runs
        if not row["passed"] and str(row["recipe"]) in recipes
    ]
    total = pass_cell(runs)
    validation_report_figures: dict[str, object] = {
        "runs": total["runs"],
        "passed": total["passed"],
        "pass_rate_bp": total["pass_rate_bp"],
        "by_circuit": circuits,
        "failed_runs": sorted_by(failed, "run_on"),
        "verified": count_where(runs, "status", "verified"),
    }
    return period_report(period, **validation_report_figures)


def _alarm_row(row: Record, equipment: dict[str, Record], today: date) -> dict[str, object]:
    named = equipment.get(str(row["equipment"]))
    age = (today - (date_of(row["raised_on"]) or today)).days
    return {
        **pick(
            row,
            "code",
            "equipment",
            "raised_on",
            "raised_at",
            "alarm_type",
            "severity",
            "status",
            "cleared_on",
        ),
        "equipment_name": named["name"] if named else "",
        "age_days": age if row["status"] != "cleared" else 0,
    }


def alarm_register(store: Store, today: date) -> dict[str, object]:
    """CIP alarms, uncleared critical first, with equipment names."""
    equipment = records_by_code(store, "equipment")
    rows = [_alarm_row(row, equipment, today) for row in store.all_records("cip_alarm")]
    severity_rank = {"critical": 0, "major": 1, "minor": 2}
    rows.sort(
        key=lambda row: (
            row["status"] == "cleared",
            severity_rank.get(str(row["severity"]), 3),
            str(row["raised_on"]),
        )
    )
    open_rows = [row for row in rows if row["status"] != "cleared"]
    open_by_severity = count_by(open_rows, "severity")
    open_by_status = count_by(open_rows, "status")
    alarm_register_figures: dict[str, object] = {
        "alarms": rows,
        "open_count": len(open_rows),
        "critical_open": open_by_severity.get("critical", 0),
        "escalated": open_by_status.get("escalated", 0),
        "by_type": count_by(rows, "alarm_type"),
        "oldest_open_age_days": max((int(str(row["age_days"])) for row in open_rows), default=0),
    }
    return as_of_report(today, **alarm_register_figures)


def _stock_check_row(row: Record, lots: dict[str, Record]) -> dict[str, object]:
    lot = lots.get(str(row["lot"]))
    book_ml = int(row["book_ml"] or 0)
    return {
        **pick(row, "code", "lot", "checked_on", "counted_ml", "book_ml", "variance_ml", "status"),
        "chemical": lot["chemical"] if lot else "",
        "variance_bp": ratio_bp(int(row["variance_ml"] or 0), book_ml or 1) if book_ml else 0,
    }


def stock_check_report(store: Store, period: str) -> dict[str, object]:
    """Chemical stock counts in a period with signed variance totals."""
    lots = records_by_code(store, "cip_chemical_lot")
    checks = period_rows(store, "chemical_stock_check", "checked_on", period)
    rows = [_stock_check_row(row, lots) for row in checks]
    by_status = count_by(rows, "status")
    shortage = sum_by(rows, "status", lambda r: max(0, -int(str(r["variance_ml"]))))
    stock_check_report_figures: dict[str, object] = {
        "checks": sorted_by(rows, "checked_on"),
        "total_variance_ml": sum(sum_by(rows, "status", "variance_ml").values()),
        "shortage_ml": sum(shortage.values()),
        "investigating": by_status.get("investigated", 0),
        "unreconciled": len(rows) - by_status.get("reconciled", 0),
    }
    return period_report(period, **stock_check_report_figures)


def water_reuse_report(store: Store, period: str) -> dict[str, object]:
    """Recovered rinse water accounting for a period by equipment."""
    rows = period_rows(
        store, "rinse_water_reuse", "recorded_on", period, exclude_statuses=("void",)
    )
    cip_cells = {name: reuse_cell(group) for name, group in grouped_by(rows, "equipment").items()}
    total = reuse_cell(rows)
    recovered, reused = total["recovered_ml"], total["reused_ml"]
    ranked: list[dict[str, object]] = [
        {
            "equipment": equipment,
            **cell,
            "reuse_bp": ratio_bp(cell["reused_ml"], cell["recovered_ml"])
            if cell["recovered_ml"]
            else 0,
        }
        for equipment, cell in cip_cells.items()
    ]
    water_reuse_report_figures: dict[str, object] = {
        "records": total["records"],
        "by_equipment": ranked_by(ranked, "reused_ml"),
        "recovered_ml": recovered,
        "reused_ml": reused,
        "reuse_bp": ratio_bp(reused, recovered) if recovered else 0,
        "unaccounted_ml": total["unaccounted_ml"],
    }
    return period_report(period, **water_reuse_report_figures)


def _recipe_row(row: Record, latest: dict[str, dict[str, object]]) -> dict[str, object]:
    return {
        **pick(
            row,
            "code",
            "circuit",
            "chemical",
            "target_concentration_bp",
            "min_temperature_mdeg",
            "contact_minutes",
        ),
        "latest_validation": latest.get(str(row["code"])),
        "validated": str(row["code"]) in latest,
    }


def recipe_register(store: Store, today: date) -> dict[str, object]:
    """Active CIP recipes with their latest validation verdict."""
    latest: dict[str, dict[str, object]] = {
        key: {
            **pick(row, "run_on", "code"),
            "passed": bool(row["passed"]),
            "equipment": row["equipment"],
        }
        for key, row in latest_by(
            (row for row in store.all_records("cip_validation_run") if row["status"] != "void"),
            "recipe",
            "run_on",
        ).items()
    }
    active = store.all_records("cip_recipe", filters={"status": "active"})
    rows = [_recipe_row(row, latest) for row in active]
    recipe_register_figures: dict[str, object] = {
        "recipes": sorted_by(rows, "circuit"),
        "active_recipes": len(rows),
        "unvalidated": [row["code"] for row in rows if not row["validated"]],
        "latest_failed": [
            row["code"]
            for row in rows
            if isinstance(row["latest_validation"], dict) and not row["latest_validation"]["passed"]
        ],
    }
    return as_of_report(today, **recipe_register_figures)
