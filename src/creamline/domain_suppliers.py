"""Supplier domain rules: contract windows, slot overlaps, pricing.

Price arithmetic is exact integer work: the per-litre price adjusts
by fat/protein premiums expressed in basis points of the base price
per basis point of composition over the contract base. Composition
below base earns no premium and no penalty unless a contract says
so through its premium rates; the floor is the base price.
"""

from __future__ import annotations

import re
from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.units import apply_bp, date_of

if TYPE_CHECKING:
    from creamline.store import Store

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _minutes(raw: object, field: str) -> int:
    text = str(raw or "")
    if not _TIME_RE.match(text):
        raise ValidationError("invalid_time", f"{field} must be HH:MM, got {text!r}")
    hours, minutes = text.split(":")
    return int(hours) * 60 + int(minutes)


def _contract_validate(store: Store, values: Record, existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError("contract_window", f"contract ends {ends} before it starts {starts}")
    minimum = int(values.get("min_volume_ml") or 0)
    maximum = int(values.get("max_volume_ml") or 0)
    if maximum and minimum > maximum:
        raise ValidationError(
            "contract_volume",
            f"min volume {minimum} ml exceeds max volume {maximum} ml",
        )
    if existing is None:
        overlap = store.conn.execute(
            "SELECT code FROM contracts WHERE supplier = ? AND status IN "
            "('approved', 'active') AND starts_on <= ? AND ends_on >= ?",
            (values.get("supplier"), values.get("ends_on"), values.get("starts_on")),
        ).fetchone()
        if overlap:
            raise conflict(
                "contract_overlap",
                f"supplier {values.get('supplier')!r} already has approved/active "
                f"contract {overlap[0]!r} overlapping this window",
            )


def _slot_validate(store: Store, values: Record, existing: Record | None) -> None:
    start = _minutes(values.get("window_start"), "window_start")
    end = _minutes(values.get("window_end"), "window_end")
    if end <= start:
        raise ValidationError(
            "slot_window",
            f"delivery window {values.get('window_start')}-{values.get('window_end')} "
            "does not run forwards",
        )
    rows = store.conn.execute(
        "SELECT code, window_start, window_end FROM delivery_slots "
        "WHERE supplier = ? AND weekday = ? AND status = 'active'",
        (values.get("supplier"), values.get("weekday")),
    ).fetchall()
    own_code = existing["code"] if existing else None
    for code, other_start, other_end in rows:
        if code == own_code:
            continue
        if (
            start < _minutes(other_end, "window_end")
            and _minutes(other_start, "window_start") < end
        ):
            raise conflict(
                "slot_overlap",
                f"window overlaps slot {code!r} ({other_start}-{other_end}) "
                f"for {values.get('supplier')!r} on {values.get('weekday')}",
            )


def active_contract(store: Store, supplier: str, on: date) -> Record | None:
    """The approved/active contract covering a date, if any."""
    rows, _ = store.list_records("contract", filters={"supplier": supplier}, limit=1000)
    covering = [
        row
        for row in rows
        if row["status"] in ("approved", "active")
        and str(row["starts_on"]) <= on.isoformat() <= str(row["ends_on"])
    ]
    covering.sort(key=lambda row: str(row["starts_on"]))
    return covering[-1] if covering else None


def price_cents_per_litre(contract: Record, fat_bp: int, protein_bp: int) -> int:
    """Exact per-litre price for a composition under a contract."""
    base = int(contract["base_price_cents_per_litre"] or 0)
    fat_over = max(0, fat_bp - int(contract["base_fat_bp"] or 0))
    protein_over = max(0, protein_bp - int(contract["base_protein_bp"] or 0))
    premium_bp = fat_over * int(contract["fat_premium_bp"] or 0) + protein_over * int(
        contract["protein_premium_bp"] or 0
    )
    return base + apply_bp(base, premium_bp)


def expiring_contracts(store: Store, today: date, within_days: int) -> list[Record]:
    if within_days < 0:
        raise ValidationError("invalid_window", "within-days must not be negative")
    rows = store.all_records("contract")
    horizon = date.fromordinal(today.toordinal() + within_days).isoformat()
    return [
        row
        for row in rows
        if row["status"] in ("approved", "active")
        and today.isoformat() <= str(row["ends_on"]) <= horizon
    ]


def suppliers_summary(store: Store) -> dict[str, object]:
    return {
        "suppliers_by_status": store.count_by_status("supplier"),
        "contracts_by_status": store.count_by_status("contract"),
        "delivery_slots_by_status": store.count_by_status("delivery_slot"),
        "active_suppliers": [
            row["code"] for row in store.all_records("supplier", filters={"status": "active"})
        ],
    }


register("contract", Hooks(validate=_contract_validate))
register("delivery_slot", Hooks(validate=_slot_validate))
