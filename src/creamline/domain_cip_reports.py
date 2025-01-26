"""CIP validation reports: pass rates, alarms, stock, water reuse.

Read side of domain_cip_validation; recipes and lots are scanned
once and joined in memory, failures are recomputed from the recipe
bands so a report can never disagree with the validator.
"""

from __future__ import annotations

from datetime import date

from creamline.domain_cip_validation import validation_failures
from creamline.store_api import Store
from creamline.summaries import as_of_report, period_report, pick, ranked_by, sorted_by
from creamline.units import date_of, period_bounds, ratio_bp


def validation_report(store: Store, period: str) -> dict[str, object]:
    """Validation runs in a period by circuit, with named failures."""
    period_bounds(period)
    recipes = {str(row["code"]): row for row in store.all_records("cip_recipe")}
    runs = [
        row
        for row in store.all_records("cip_validation_run")
        if row["status"] != "void" and str(row["run_on"]).startswith(period)
    ]
    circuits: dict[str, dict[str, int]] = {}
    failed: list[dict[str, object]] = []
    for row in runs:
        recipe = recipes.get(str(row["recipe"]))
        circuit = str(recipe["circuit"]) if recipe else "unknown"
        cell = circuits.setdefault(circuit, {"runs": 0, "passed": 0})
        cell["runs"] += 1
        cell["passed"] += 1 if row["passed"] else 0
        if not row["passed"] and recipe is not None:
            failed.append(
                {
                    **pick(row, "code", "recipe", "equipment", "run_on", "operator"),
                    "circuit": circuit,
                    "failures": validation_failures(recipe, row),
                }
            )
    passed = sum(cell["passed"] for cell in circuits.values())
    return period_report(
        period,
        runs=len(runs),
        passed=passed,
        pass_rate_bp=ratio_bp(passed, len(runs)) if runs else 0,
        by_circuit={
            name: {**cell, "pass_rate_bp": ratio_bp(cell["passed"], cell["runs"])}
            for name, cell in sorted(circuits.items())
        },
        failed_runs=sorted_by(failed, "run_on"),
        verified=sum(1 for row in runs if row["status"] == "verified"),
    )


def alarm_register(store: Store, today: date) -> dict[str, object]:
    """CIP alarms, uncleared critical first, with equipment names."""
    equipment = {str(row["code"]): row for row in store.all_records("equipment")}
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
    by_type: dict[str, int] = {}
    for row in rows:
        by_type[str(row["alarm_type"])] = by_type.get(str(row["alarm_type"]), 0) + 1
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
    period_bounds(period)
    lots = {str(row["code"]): row for row in store.all_records("cip_chemical_lot")}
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
        for row in store.all_records("chemical_stock_check")
        if str(row["checked_on"]).startswith(period)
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
    period_bounds(period)
    rows = [
        row
        for row in store.all_records("rinse_water_reuse")
        if row["status"] != "void" and str(row["recorded_on"]).startswith(period)
    ]
    by_equipment: dict[str, dict[str, int]] = {}
    for row in rows:
        cell = by_equipment.setdefault(
            str(row["equipment"]),
            {"records": 0, "recovered_ml": 0, "reused_ml": 0, "discharged_ml": 0},
        )
        cell["records"] += 1
        cell["recovered_ml"] += int(row["recovered_ml"] or 0)
        cell["reused_ml"] += int(row["reused_ml"] or 0)
        cell["discharged_ml"] += int(row["discharged_ml"] or 0)
    recovered = sum(cell["recovered_ml"] for cell in by_equipment.values())
    reused = sum(cell["reused_ml"] for cell in by_equipment.values())
    ranked: list[dict[str, object]] = [
        {
            "equipment": equipment,
            **cell,
            "reuse_bp": ratio_bp(cell["reused_ml"], cell["recovered_ml"])
            if cell["recovered_ml"]
            else 0,
            "unaccounted_ml": cell["recovered_ml"] - cell["reused_ml"] - cell["discharged_ml"],
        }
        for equipment, cell in by_equipment.items()
    ]
    return period_report(
        period,
        records=len(rows),
        by_equipment=ranked_by(ranked, "reused_ml"),
        recovered_ml=recovered,
        reused_ml=reused,
        reuse_bp=ratio_bp(reused, recovered) if recovered else 0,
        unaccounted_ml=recovered
        - reused
        - sum(cell["discharged_ml"] for cell in by_equipment.values()),
    )


def recipe_register(store: Store, today: date) -> dict[str, object]:
    """Active CIP recipes with their latest validation verdict."""
    latest: dict[str, dict[str, object]] = {}
    for row in store.all_records("cip_validation_run"):
        if row["status"] == "void":
            continue
        key = str(row["recipe"])
        if key not in latest or str(row["run_on"]) > str(latest[key]["run_on"]):
            latest[key] = {
                "run_on": row["run_on"],
                "code": row["code"],
                "passed": bool(row["passed"]),
                "equipment": row["equipment"],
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
