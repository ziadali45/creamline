"""Milk payment reports: run detail, history, registers, ageing.

Read side of domain_milk_payment: every report batches its scans
(one per joined entity) and groups in memory; no per-row queries.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    period_report,
    pick,
    ranked_by,
    records_by_code,
    sorted_by,
    sum_by,
)
from creamline.units import date_of, period_bounds, ratio_bp


def payment_run_detail(store: Store, code: str) -> dict[str, object]:
    """One run with its lines, deduction share, and advice state."""
    run = store.get("milk_payment_run", code)
    lines = [
        row
        for row in store.all_records("supplier_payment_line", filters={"run": code})
        if row["status"] != "void"
    ]
    advices = store.all_records("payment_advice")
    advised = {str(row["line"]) for row in advices if row["status"] != "disputed"}
    disputed = {str(row["line"]) for row in advices if row["status"] == "disputed"}
    gross = sum(int(row["gross_cents"] or 0) for row in lines)
    deductions = sum(int(row["deductions_cents"] or 0) for row in lines)
    return {
        **pick(run, "code", "period", "run_on", "status", "total_cents"),
        "lines": ranked_by(
            [
                {
                    **pick(
                        row,
                        "code",
                        "supplier",
                        "loads",
                        "volume_ml",
                        "weighted_fat_bp",
                        "weighted_protein_bp",
                        "gross_cents",
                        "deductions_cents",
                        "bonus_cents",
                        "net_cents",
                    ),
                    "advised": str(row["code"]) in advised,
                    "disputed": str(row["code"]) in disputed,
                }
                for row in lines
            ],
            "net_cents",
        ),
        "gross_cents": gross,
        "deductions_cents": deductions,
        "deduction_share_bp": ratio_bp(deductions, gross) if gross else 0,
        "reconciles": sum(int(row["net_cents"] or 0) for row in lines)
        == int(run["total_cents"] or 0),
    }


def _payment_line_row(row: Record, runs: dict[str, Record]) -> dict[str, object]:
    run = runs[str(row["run"])]
    return {
        **pick(row, "code", "run", "loads", "volume_ml", "gross_cents", "net_cents"),
        "period": run["period"],
        "run_status": run["status"],
    }


def supplier_payment_history(store: Store, supplier_code: str) -> dict[str, object]:
    """Every payment line for one supplier, newest run first."""
    supplier = store.get("supplier", supplier_code)
    runs = records_by_code(store, "milk_payment_run")
    lines = store.all_records("supplier_payment_line", filters={"supplier": supplier_code})
    live = [row for row in lines if row["status"] != "void" and str(row["run"]) in runs]
    rows = [_payment_line_row(row, runs) for row in live]
    paid = [row for row in rows if row["run_status"] == "paid"]
    return {
        "supplier": supplier["code"],
        "lines": sorted_by(rows, "period", reverse=True),
        "paid_cents": sum(int(str(row["net_cents"])) for row in paid),
        "outstanding_cents": sum(
            int(str(row["net_cents"])) for row in rows if row["run_status"] != "paid"
        ),
    }


def deduction_register(store: Store, period: str) -> dict[str, object]:
    """Quality deductions for a period by reason and status."""
    period_bounds(period)
    rows = store.all_records("quality_deduction", filters={"period": period})
    by_reason = sum_by(rows, "reason", "amount_cents")
    by_status = sum_by(rows, "status", "amount_cents")
    deduction_register_figures: dict[str, object] = {
        "deductions": sorted_by(
            [
                pick(row, "code", "supplier", "reason", "amount_cents", "loads_affected", "status")
                for row in rows
            ],
            "supplier",
        ),
        "by_reason_cents": by_reason,
        "by_status_cents": by_status,
        "assessed_cents": by_status.get("assessed", 0),
    }
    return period_report(period, **deduction_register_figures)


def _bonus_row(row: Record) -> dict[str, object]:
    return {
        **pick(
            row,
            "code",
            "supplier",
            "threshold_ml",
            "delivered_ml",
            "rate_cents_per_litre",
            "earned_cents",
            "status",
        ),
        "attainment_bp": ratio_bp(int(row["delivered_ml"] or 0), int(row["threshold_ml"] or 1)),
    }


def bonus_ledger(store: Store, period: str) -> dict[str, object]:
    """Volume bonuses for a period with threshold attainment."""
    period_bounds(period)
    bonuses = store.all_records("volume_bonus", filters={"period": period})
    rows = [_bonus_row(row) for row in bonuses]
    bonus_ledger_figures: dict[str, object] = {
        "bonuses": ranked_by(rows, "earned_cents"),
        "earned_cents": sum(
            int(str(row["earned_cents"])) for row in rows if row["status"] in ("earned", "paid")
        ),
        "forfeited_cents": sum(
            int(str(row["earned_cents"])) for row in rows if row["status"] == "forfeited"
        ),
    }
    return period_report(period, **bonus_ledger_figures)


def _unpaid_run_row(row: Record, today: date) -> dict[str, object]:
    return {
        **pick(row, "code", "period", "run_on", "status", "total_cents", "supplier_count"),
        "age_days": (today - (date_of(row["run_on"]) or today)).days,
    }


def unpaid_runs(store: Store, today: date) -> dict[str, object]:
    """Draft and approved runs awaiting payment, oldest period first."""
    open_runs = [
        r for r in store.all_records("milk_payment_run") if r["status"] in ("draft", "approved")
    ]
    rows = [_unpaid_run_row(row, today) for row in open_runs]
    unpaid_runs_figures: dict[str, object] = {
        "runs": sorted_by(rows, "period"),
        "outstanding_cents": sum(int(str(row["total_cents"])) for row in rows),
        "approved_cents": sum(
            int(str(row["total_cents"])) for row in rows if row["status"] == "approved"
        ),
    }
    return as_of_report(today, **unpaid_runs_figures)
