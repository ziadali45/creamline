"""Inspections that name unsafe machines, tools out, parts in.

The latest verified inspection per equipment is the one that
counts: older passes do not cover a newer unsafe finding. A
named tool is out once at a time, and part receipts move stock
in the same transaction that records them, mirroring issues.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date

from creamline.declarations import Record, Value
from creamline.domain_workshop import move_part_stock
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    grouped_by,
    latest_by,
    period_report,
    period_rows,
    pick,
    sum_by,
)
from creamline.units import date_of


def _inspection_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    inspected = date_of(values.get("inspected_on"))
    due = date_of(values.get("next_due_on"))
    if inspected and due and due <= inspected:
        raise ValidationError(
            "inspection_due_not_after",
            f"next inspection due {due} is not after this one on {inspected}",
        )
    result = str(values.get("result"))
    defects = int(values.get("defect_count") or 0)
    if result == "pass" and defects:
        raise ValidationError(
            "inspection_pass_with_defects",
            f"a pass with {defects} defects is not a pass; record defects_found",
        )
    if result != "pass" and not str(values.get("notes") or "").strip():
        raise ValidationError(
            "inspection_notes_required", f"a {result} inspection must state its findings in notes"
        )
    if result == "defects_found" and not defects:
        raise ValidationError(
            "inspection_defect_count_missing", "defects_found needs a defect count above zero"
        )


def _loan_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    loaned, due = date_of(values.get("loaned_on")), date_of(values.get("due_on"))
    if loaned and due and due < loaned:
        raise ValidationError(
            "tool_loan_window", f"tool due back {due} before it went out {loaned}"
        )
    if values.get("status") not in (None, "loaned"):
        return
    own = str(existing["code"]) if existing else ""
    tool = str(values.get("tool_name") or "").strip().lower()
    out = [
        row
        for row in store.all_records("tool_loan", filters={"status": "loaned"})
        if str(row["tool_name"]).strip().lower() == tool and str(row["code"]) != own
    ]
    if out:
        raise conflict(
            "tool_already_out",
            f"{values.get('tool_name')} is already out to "
            f"{out[0]['borrower']} as {out[0]['code']!r}",
        )


def _receipt_validate(store: Store, values: dict[str, Value]) -> None:
    part = store.get("spare_part", str(values.get("part")))
    if part["status"] != "active":
        raise conflict(
            "receipt_obsolete_part",
            f"part {part['code']!r} is {part['status']}; receipts stock live parts",
        )


def _receipt_after_create(store: Store, record: Record, actor: str) -> None:
    move_part_stock(store, record, actor, "part_received")


def _receipt_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "void":
        return
    part = store.get("spare_part", str(record["part"]))
    if int(part["stock_count"] or 0) < int(record["units"] or 0):
        raise conflict(
            "receipt_void_below_stock",
            f"voiding receipt {record['code']!r} would take "
            f"{part['code']!r} below zero stock; the parts are already issued",
        )
    move_part_stock(store, record, actor, "part_receipt_voided")


register("equipment_inspection", validate=_inspection_validate)
register("tool_loan", validate=_loan_validate)
register(
    "part_receipt",
    validate_create=_receipt_validate,
    after_create=_receipt_after_create,
    after_transition=_receipt_after_transition,
)


def _inspection_row(equipment: str, row: Record, today: date) -> dict[str, object]:
    due = date.fromisoformat(str(row["next_due_on"]))
    return {
        **pick(
            row,
            "code",
            "inspected_on",
            "next_due_on",
            "result",
            "defect_count",
            "checklist",
        ),
        "equipment": equipment,
        "days_until_due": (due - today).days,
        "overdue": due < today,
        "unsafe": row["result"] == "unsafe",
    }


def inspection_due(store: Store, today: date) -> dict[str, object]:
    """Latest verified inspection per equipment, due pressure named."""
    verified = store.all_records("equipment_inspection", filters={"status": "verified"})
    latest = latest_by(verified, "equipment", "inspected_on")
    rows = [_inspection_row(equipment, row, today) for equipment, row in sorted(latest.items())]
    rows.sort(key=lambda row: (str(row["next_due_on"]), str(row["equipment"])))
    inspected = set(latest)
    inspection_due_figures: dict[str, object] = {
        "equipment": rows,
        "inspected_equipment": len(rows),
        "overdue": sum(1 for row in rows if row["overdue"]),
        "due_within_30d": sum(1 for row in rows if 0 <= int(str(row["days_until_due"])) <= 30),
        "unsafe_equipment": [str(row["equipment"]) for row in rows if row["unsafe"]],
        "never_inspected": sorted(
            str(item["code"])
            for item in store.all_records("equipment")
            if item["status"] != "retired" and str(item["code"]) not in inspected
        ),
        "unverified_inspections": len(
            store.all_records("equipment_inspection", filters={"status": "recorded"})
        ),
    }
    return as_of_report(today, **inspection_due_figures)


def _tool_loan_row(row: Record, today: date) -> dict[str, object]:
    due = date.fromisoformat(str(row["due_on"]))
    return {
        **pick(row, "code", "tool_name", "borrower", "loaned_on", "due_on"),
        "days_out": (today - date.fromisoformat(str(row["loaned_on"]))).days,
        "days_overdue": max((today - due).days, 0),
        "overdue": due < today,
    }


def tool_loans(store: Store, today: date) -> dict[str, object]:
    """Tools currently out, overdue borrowers named first."""
    loaned = store.all_records("tool_loan", filters={"status": "loaned"})
    rows = [_tool_loan_row(row, today) for row in loaned]
    rows.sort(key=lambda row: (-int(str(row["days_overdue"])), str(row["tool_name"])))
    tool_loans_figures: dict[str, object] = {
        "loans": rows,
        "tools_out": len(rows),
        "overdue_loans": sum(1 for row in rows if row["overdue"]),
        "borrowers": sorted({str(row["borrower"]) for row in rows}),
        "lost_tools": [
            str(row["tool_name"])
            for row in store.all_records("tool_loan", filters={"status": "lost"})
        ],
    }
    return as_of_report(today, **tool_loans_figures)


def receipt_spend(row: Mapping[str, object]) -> int:
    """Exact cents on one part receipt: units times its delivery price."""
    return int(str(row["units"] or 0)) * int(str(row["unit_cost_cents"] or 0))


def part_receipts(store: Store, period: str) -> dict[str, object]:
    """Parts received in a period, units and spend by part."""
    receipts = period_rows(
        store, "part_receipt", "received_on", period, only_statuses=("recorded",)
    )
    units, spent = sum_by(receipts, "part", "units"), sum_by(receipts, "part", receipt_spend)
    grouped = grouped_by(receipts, "part")
    part_receipts_figures: dict[str, object] = {
        "parts": [
            {
                "part": part,
                "receipts": len(grouped[part]),
                "units": units[part],
                "spend_cents": spent[part],
            }
            for part in sorted(grouped)
        ],
        "receipt_count": len(receipts),
        "units_received": sum(int(r["units"] or 0) for r in receipts),
        "spend_cents": sum(spent.values()),
        "suppliers": sorted({str(r["supplier_name"]) for r in receipts if r["supplier_name"]}),
    }
    return period_report(period, **part_receipts_figures)
