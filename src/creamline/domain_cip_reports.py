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
    grouped_by,
    latest_by,
    period_report,
    period_rows,
    pick,
    ranked_by,
    records_by_code,
    sorted_by,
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
    totals = {
        field: sum(int(row[field] or 0) for row in group)
        for field in ("recovered_ml", "reused_ml", "discharged_ml")
    }
    unaccounted = totals["recovered_ml"] - totals["reused_ml"] - totals["discharged_ml"]
    return {"records": len(group), **totals, "unaccounted_ml": unaccounted}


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
    passed = sum(cell["passed"] for cell in circuits.values())
    return period_report(
        period,
        runs=len(runs),
        passed=passed,
        pass_rate_bp=ratio_bp(passed, len(runs)) if runs else 0,
        by_circuit=circuits,
        failed_runs=sorted_by(failed, "run_on"),
        verified=sum(1 for row in runs if row["status"] == "verified"),
    )


def alarm_register(store: Store, today: date) -> dict[str, object]:
    """CIP alarms, uncleared critical first, with equipment names."""
    equipment = records_by_code(store, "equipment")
    rows: list[dict[str, object]] = [
        {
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
            "equipment_name": equipment[str(row["equipment"])]["name"]
            if str(row["equipment"]) in equipment
            else "",
            "age_days": (today - (date_of(row["raised_on"]) or today)).days
            if row["status"] != "cleared"
            else 0,
        }
        for row in store.all_records("cip_alarm")
    ]
    severity_rank = {"critical": 0, "major": 1, "minor": 2}
    rows.sort(
        key=lambda row: (
            row["status"] == "cleared",
            severity_rank.get(str(row["severity"]), 3),
            str(row["raised_on"]),
        )
    )
    open_rows = [row for row in rows if row["status"] != "cleared"]
    by_type = count_by(rows, "alarm_type")
    return as_of_report(
        today,
        alarms=rows,
        open_count=len(open_rows),
        critical_open=sum(1 for row in open_rows if row["severity"] == "critical"),
        escalated=sum(1 for row in open_rows if row["status"] == "escalated"),
        by_type=by_type,
        oldest_open_age_days=max((int(str(row["age_days"])) for row in open_rows), default=0),
    )


def stock_check_report(store: Store, period: str) -> dict[str, object]:
    """Chemical stock counts in a period with signed variance totals."""
    lots = records_by_code(store, "cip_chemical_lot")
    rows: list[dict[str, object]] = [
        {
            **pick(
                row, "code", "lot", "checked_on", "counted_ml", "book_ml", "variance_ml", "status"
            ),
            "chemical": lots[str(row["lot"])]["chemical"] if str(row["lot"]) in lots else "",
            "variance_bp": ratio_bp(int(row["variance_ml"] or 0), int(row["book_ml"] or 1))
            if int(row["book_ml"] or 0)
            else 0,
        }
        for row in period_rows(store, "chemical_stock_check", "checked_on", period)
    ]
    shortages = [row for row in rows if int(str(row["variance_ml"])) < 0]
    return period_report(
        period,
        checks=sorted_by(rows, "checked_on"),
        total_variance_ml=sum(int(str(row["variance_ml"])) for row in rows),
        shortage_ml=sum(-int(str(row["variance_ml"])) for row in shortages),
        investigating=sum(1 for row in rows if row["status"] == "investigated"),
        unreconciled=sum(1 for row in rows if row["status"] != "reconciled"),
    )


def water_reuse_report(store: Store, period: str) -> dict[str, object]:
    """Recovered rinse water accounting for a period by equipment."""
    rows = period_rows(
        store, "rinse_water_reuse", "recorded_on", period, exclude_statuses=("void",)
    )
    cells = {name: reuse_cell(group) for name, group in grouped_by(rows, "equipment").items()}
    recovered = sum(cell["recovered_ml"] for cell in cells.values())
    reused = sum(cell["reused_ml"] for cell in cells.values())
    ranked: list[dict[str, object]] = [
        {
            "equipment": equipment,
            **cell,
            "reuse_bp": ratio_bp(cell["reused_ml"], cell["recovered_ml"])
            if cell["recovered_ml"]
            else 0,
        }
        for equipment, cell in cells.items()
    ]
    return period_report(
        period,
        records=len(rows),
        by_equipment=ranked_by(ranked, "reused_ml"),
        recovered_ml=recovered,
        reused_ml=reused,
        reuse_bp=ratio_bp(reused, recovered) if recovered else 0,
        unaccounted_ml=sum(cell["unaccounted_ml"] for cell in cells.values()),
    )


def recipe_register(store: Store, today: date) -> dict[str, object]:
    """Active CIP recipes with their latest validation verdict."""
    latest = {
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
    rows: list[dict[str, object]] = [
        {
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
        for row in store.all_records("cip_recipe", filters={"status": "active"})
    ]
    return as_of_report(
        today,
        recipes=sorted_by(rows, "circuit"),
        active_recipes=len(rows),
        unvalidated=[row["code"] for row in rows if not row["validated"]],
        latest_failed=[
            row["code"]
            for row in rows
            if isinstance(row["latest_validation"], dict) and not row["latest_validation"]["passed"]
        ],
    )
