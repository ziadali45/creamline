"""Expense period analytics: category and supplier spend, approval state.

The sales summary states approved expenses as one all-time total
and the margin report folds the period total into contribution;
this is the expense cohort itself. Expenses are judged by
``incurred_on`` in the period: approved spend is figured,
recorded (awaiting a second actor) and void sit beside, never
inside the totals. Supplier is free text, so unstated suppliers
are counted apart rather than grouped as a supplier. Pending
ageing reads every recorded expense incurred on or before period
end, not only the cohort. Each scan is batched and grouped in
memory; no per-row store calls.
"""

from __future__ import annotations

from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    cells_of,
    code_list,
    count_where,
    distribution,
    grouped_by,
    in_period,
    median_of,
    ordered_by,
    ratio_bp_or_none,
    repeat_names,
    share_of,
    sorted_counts,
    top_of,
    total_of,
)
from creamline.units import (
    WEEKDAYS,
    date_of,
    delta_bp,
    int_field,
    mean_of,
    period_bounds,
    previous_period,
)

_EXPENSE_BASIS = {
    "cohort": "expense incurred_on in period; approved figured, recorded and void beside",
    "supplier": "free-text supplier_name; unstated counted apart, never a supplier",
    "pending": "recorded expenses incurred on or before period end, aged at period end",
    "duplicates": "same supplier, amount and incurred date among live expenses",
    "gaps": "receipt, tax, payment, budget and approver unrecorded",
}
_EXPENSE_GAPS = dict.fromkeys(
    ("receipt_ref", "tax_cents", "paid_on", "payment_method", "budget_cents", "approver")
)
_AGE_BUCKETS = ((7, "0_7_days"), (30, "8_30_days"), (90, "31_90_days"))


def _amount(row: Record) -> int:
    return int_field(row, "amount_cents")


def _supplier(row: Record) -> str:
    return str(row.get("supplier_name") or "").strip()


def _live(rows: list[Record]) -> list[Record]:
    return [row for row in rows if row["status"] != "void"]


def _category_cells(rows: list[Record], prior: list[Record]) -> dict[str, dict[str, object]]:
    approved_total = total_of([row for row in rows if row["status"] == "approved"], "amount_cents")
    prior_by = grouped_by([row for row in prior if row["status"] == "approved"], "category")

    def cell(group: list[Record]) -> dict[str, object]:
        approved = [row for row in group if row["status"] == "approved"]
        amounts = [_amount(row) for row in approved]
        category = str(group[0]["category"])
        prior_cents = total_of(prior_by.get(category, []), "amount_cents")
        return {
            "expenses": len(group),
            "approved": len(approved),
            "approved_cents": sum(amounts),
            "share_bp": ratio_bp_or_none(sum(amounts), approved_total),
            "mean_cents": mean_of(amounts),
            "median_cents": median_of(amounts),
            "largest_cents": max(amounts) if amounts else None,
            "recorded_cents": total_of(
                [row for row in group if row["status"] == "recorded"], "amount_cents"
            ),
            "void": count_where(group, "status", "void"),
            "suppliers": len({_supplier(row) for row in _live(group) if _supplier(row)}),
            "previous_approved_cents": prior_cents,
            "approved_delta_bp": delta_bp(sum(amounts), prior_cents),
        }

    return cells_of(grouped_by(rows, "category"), cell)


def _supplier_cells(rows: list[Record]) -> dict[str, dict[str, object]]:
    stated = [row for row in _live(rows) if _supplier(row)]
    approved_total = total_of([row for row in rows if row["status"] == "approved"], "amount_cents")

    def cell(group: list[Record]) -> dict[str, object]:
        approved = [row for row in group if row["status"] == "approved"]
        cents = total_of(approved, "amount_cents")
        return {
            "expenses": len(group),
            "approved_cents": cents,
            "share_bp": ratio_bp_or_none(cents, approved_total),
            "categories": sorted({str(row["category"]) for row in group}),
            "recorded_cents": total_of(
                [row for row in group if row["status"] == "recorded"], "amount_cents"
            ),
            "largest_cents": max((_amount(row) for row in approved), default=None),
            "first_incurred_on": min(str(row["incurred_on"]) for row in group),
            "last_incurred_on": max(str(row["incurred_on"]) for row in group),
        }

    return cells_of(grouped_by(stated, _supplier), cell)


def _duplicates(rows: list[Record]) -> dict[str, object]:
    live = [row for row in _live(rows) if _supplier(row)]
    exact: dict[str, list[Record]] = {}
    repeated: dict[str, list[Record]] = {}
    for row in live:
        exact.setdefault(f"{_supplier(row)}|{_amount(row)}|{row['incurred_on']}", []).append(row)
        repeated.setdefault(f"{_supplier(row)}|{_amount(row)}", []).append(row)
    suspects = {key: group for key, group in exact.items() if len(group) > 1}
    return {
        "exact_duplicate_groups": {
            key: code_list(ordered_by(group, "code")) for key, group in sorted(suspects.items())
        },
        "exact_duplicate_expenses": sum(len(group) for group in suspects.values()),
        "exact_duplicate_cents": sum(
            total_of(group, "amount_cents") for group in suspects.values()
        ),
        "repeat_supplier_amounts": repeat_names(
            {key: len(group) for key, group in repeated.items()}
        ),
    }


def _pending(all_rows: list[Record], end: date) -> dict[str, object]:
    pending = [
        row
        for row in all_rows
        if row["status"] == "recorded" and (date_of(row["incurred_on"]) or end) <= end
    ]
    ages = [(end - (date_of(row["incurred_on"]) or end)).days for row in pending]
    expense_buckets = {label: 0 for _, label in _AGE_BUCKETS}
    expense_buckets["over_90_days"] = 0
    bucket_cents = dict.fromkeys(expense_buckets, 0)
    for row, age in zip(pending, ages, strict=True):
        label = next((name for limit, name in _AGE_BUCKETS if age <= limit), "over_90_days")
        expense_buckets[label] += 1
        bucket_cents[label] += _amount(row)
    oldest = sorted(pending, key=lambda row: str(row["incurred_on"]))[:5]
    return {
        "pending_at_period_end": len(pending),
        "pending_cents": total_of(pending, "amount_cents"),
        "age_buckets": expense_buckets,
        "age_bucket_cents": bucket_cents,
        "oldest_pending": [
            {
                "code": str(row["code"]),
                "incurred_on": str(row["incurred_on"]),
                "age_days": (end - (date_of(row["incurred_on"]) or end)).days,
                "amount_cents": _amount(row),
                "category": str(row["category"]),
            }
            for row in oldest
        ],
        "pending_by_category": sorted_counts(pending, "category"),
        "pending_recorded_by": sorted_counts(pending, "created_by"),
    }


def _cadence(approved: list[Record]) -> dict[str, object]:
    days = sorted({d for row in approved if (d := date_of(row["incurred_on"]))})
    gaps = [(later - earlier).days for earlier, later in pairwise(days)]
    weekday_cents = {name: 0 for name in WEEKDAYS}
    for row in approved:
        day = date_of(row["incurred_on"])
        if day is not None:
            weekday_cents[WEEKDAYS[day.weekday()]] += _amount(row)
    return {
        "active_days": len(days),
        "expenses_per_active_day_x100": (len(approved) * 100 // len(days) if days else None),
        "longest_gap_days": max(gaps) if gaps else None,
        "mean_gap_days": mean_of(gaps),
        "approved_cents_by_weekday": weekday_cents,
        "weekend_approved_cents": weekday_cents["saturday"] + weekday_cents["sunday"],
    }


def expense_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Category, supplier and approval figures for one expense period."""
    _, end = period_bounds(period)
    all_rows = store.all_records("expense")
    rows = in_period(all_rows, "incurred_on", period)
    prior = in_period(all_rows, "incurred_on", previous_period(period))
    approved = [row for row in rows if row["status"] == "approved"]
    recorded = [row for row in rows if row["status"] == "recorded"]
    voided = [row for row in rows if row["status"] == "void"]
    prior_approved = [row for row in prior if row["status"] == "approved"]
    amounts = [_amount(row) for row in approved]
    approved_cents = sum(amounts)
    supplier_cells = _supplier_cells(rows)
    supplier_cents = {
        name: int(str(cell["approved_cents"])) for name, cell in supplier_cells.items()
    }
    category_cells = _category_cells(rows, prior)
    category_cents = {
        name: int(str(cell["approved_cents"])) for name, cell in category_cells.items()
    }
    largest = sorted(approved, key=lambda row: (-_amount(row), str(row["code"])))[:5]
    round_amounts = [row for row in approved if _amount(row) % 1000 == 0]
    expense_sections: dict[str, object] = {
        "headline": {
            "expenses": len(rows),
            "approved": len(approved),
            "approved_cents": approved_cents,
            "recorded": len(recorded),
            "recorded_cents": total_of(recorded, "amount_cents"),
            "void": len(voided),
            "void_cents": total_of(voided, "amount_cents"),
            "approval_share_bp": share_of(approved, _live(rows)),
            "amount_distribution": distribution(amounts),
            "largest_expenses": [
                {
                    "code": str(row["code"]),
                    "category": str(row["category"]),
                    "supplier_name": _supplier(row) or None,
                    "incurred_on": str(row["incurred_on"]),
                    "amount_cents": _amount(row),
                    "share_bp": ratio_bp_or_none(_amount(row), approved_cents),
                }
                for row in largest
            ],
            "top_category": top_of(category_cents, approved_cents, "approved_cents"),
            "top_supplier": top_of(supplier_cents, approved_cents, "approved_cents"),
            "supplier_stated_share_bp": share_of(
                [row for row in _live(rows) if _supplier(row)], _live(rows)
            ),
            "unstated_supplier_approved_cents": total_of(
                [row for row in approved if not _supplier(row)], "amount_cents"
            ),
            "notes_coverage_bp": share_of(
                [row for row in _live(rows) if str(row.get("notes") or "").strip()],
                _live(rows),
            ),
            "round_amount_approved": len(round_amounts),
            "round_amount_share_bp": share_of(round_amounts, approved),
            "recorded_by": sorted_counts(_live(rows), "created_by"),
            "categories_used": len(category_cells),
            "suppliers_used": len(supplier_cells),
            "single_expense_suppliers": sorted(
                name for name, cell in supplier_cells.items() if cell["expenses"] == 1
            ),
            "repeat_suppliers": sorted(
                name for name, cell in supplier_cells.items() if int(str(cell["expenses"])) >= 2
            ),
        },
        "by_category": category_cells,
        "by_supplier": supplier_cells,
        "duplicates": _duplicates(rows),
        "pending": _pending(all_rows, end),
        "cadence": _cadence(approved),
        "previous_period": {
            "period": previous_period(period),
            "approved": len(prior_approved),
            "approved_cents": total_of(prior_approved, "amount_cents"),
            "approved_delta_bp": delta_bp(approved_cents, total_of(prior_approved, "amount_cents")),
            "recorded_cents": total_of(
                [row for row in prior if row["status"] == "recorded"], "amount_cents"
            ),
            "void": count_where(prior, "status", "void"),
        },
    }
    return analytics_report(period, _EXPENSE_BASIS, expense_sections, gaps=dict(_EXPENSE_GAPS))
