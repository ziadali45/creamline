"""Compliance domain rules: inspection closure and certificate windows.

An inspection with a conditional or fail result closes only when
every corrective action is done or waived. A certificate expires
after it is issued, never before. Summaries surface overdue
actions and certificates expiring inside a window.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import date_of

if TYPE_CHECKING:
    from creamline.store import Store


def _inspection_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "closed" or record["result"] == "pass":
        return
    open_actions = [
        row["code"]
        for row in store.all_records(
            "compliance_action", filters={"inspection": str(record["code"])}
        )
        if row["status"] == "open"
    ]
    if open_actions:
        raise conflict(
            "inspection_actions_open",
            f"inspection {record['code']!r} result {record['result']} cannot "
            f"close with open corrective actions {open_actions}",
        )


def _certificate_validate(store: Store, values: Record, existing: Record | None) -> None:
    issued, expires = date_of(values.get("issued_on")), date_of(values.get("expires_on"))
    if issued and expires and expires <= issued:
        raise ValidationError(
            "certificate_window",
            f"certificate expires {expires} on or before issue {issued}",
        )


def _action_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] == "done" and not record["done_on"]:
        store.adjust(
            "compliance_action",
            str(record["code"]),
            {"done_on": date.today().isoformat()},
            actor,
            action="completed",
            detail="done_on",
        )


def expiring_certificates(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Active certificates expiring inside the window, soonest first."""
    horizon = (today + timedelta(days=within_days)).isoformat()
    rows: list[dict[str, object]] = [
        {
            "code": row["code"],
            "kind": row["kind"],
            "issuer": row["issuer"],
            "expires_on": row["expires_on"],
        }
        for row in store.all_records("certificate", filters={"status": "active"})
        if today.isoformat() <= str(row["expires_on"]) <= horizon
    ]
    return sorted(rows, key=lambda row: str(row["expires_on"]))


def compliance_summary(store: Store, today: date) -> dict[str, object]:
    overdue = [
        {
            "code": row["code"],
            "inspection": row["inspection"],
            "description": row["description"],
            "due_on": row["due_on"],
            "owner": row["owner"],
        }
        for row in store.all_records("compliance_action", filters={"status": "open"})
        if str(row["due_on"]) < today.isoformat()
    ]
    expiring = expiring_certificates(store, today, 60)
    return merged_summary(
        store,
        {
            "overdue_actions": overdue,
            "overdue_count": len(overdue),
            "expiring_60d": expiring,
            "expiring_count": len(expiring),
        },
        inspections="inspection",
        actions="compliance_action",
        certificates="certificate",
    )


register("inspection", Hooks(before_transition=_inspection_before_transition))
register("compliance_action", Hooks(after_transition=_action_after_transition))
register("certificate", Hooks(validate=_certificate_validate))
