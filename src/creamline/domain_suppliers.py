"""Supplier domain rules: contract windows, slot overlaps, pricing.

Price arithmetic is exact integer work: the per-litre price adjusts
by fat/protein premiums expressed in basis points of the base price
per basis point of composition over the contract base. Composition
below base earns no premium and no penalty unless a contract says
so through its premium rates; the floor is the base price.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import apply_bp, date_of, minutes_of_day, weighted_average_bp

if TYPE_CHECKING:
    from creamline.store import Store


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
    start = minutes_of_day(values.get("window_start"), "window_start")
    end = minutes_of_day(values.get("window_end"), "window_end")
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
            start < minutes_of_day(other_end, "window_end")
            and minutes_of_day(other_start, "window_start") < end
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


def expiring_contracts(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    if within_days < 0:
        raise ValidationError("invalid_window", "within-days must not be negative")
    horizon = date.fromordinal(today.toordinal() + within_days).isoformat()
    rows: list[dict[str, object]] = [
        {
            "code": row["code"],
            "supplier": row["supplier"],
            "ends_on": row["ends_on"],
            "status": row["status"],
        }
        for row in store.all_records("contract")
        if row["status"] in ("approved", "active")
        and today.isoformat() <= str(row["ends_on"]) <= horizon
    ]
    return sorted(rows, key=lambda row: str(row["ends_on"]))


def suppliers_summary(store: Store) -> dict[str, object]:
    return merged_summary(
        store,
        {
            "active_suppliers": [
                row["code"] for row in store.all_records("supplier", filters={"status": "active"})
            ],
        },
        suppliers="supplier",
        contracts="contract",
        delivery_slots="delivery_slot",
    )


register("contract", Hooks(validate=_contract_validate))


def supplier_scorecard(store: Store, period: str) -> dict[str, object]:
    """Per-supplier intake quality for a YYYY-MM period.

    Rejection rate in basis points of loads, volume-weighted fat
    and protein over accepted loads, worst somatic cell and
    bacterial counts seen, and antibiotic positives. Suppliers
    with no loads in the period are omitted, not zero-filled.
    """
    if len(period) != 7 or period[4] != "-":
        raise ValidationError("invalid_period", f"period {period!r} is not YYYY-MM")
    loads = [
        row
        for row in store.all_records("milk_intake")
        if str(row["received_on"]).startswith(period)
    ]
    suppliers: dict[str, list[Record]] = {}
    for row in loads:
        suppliers.setdefault(str(row["supplier"]), []).append(row)
    rows: list[dict[str, object]] = []
    for supplier in sorted(suppliers):
        own = suppliers[supplier]
        accepted = [r for r in own if r["status"] in ("accepted", "processed")]
        rejected = [r for r in own if r["status"] in ("rejected", "archived")]
        rows.append(
            {
                "supplier": supplier,
                "loads": len(own),
                "accepted_loads": len(accepted),
                "rejected_loads": len(rejected),
                "rejection_bp": len(rejected) * 10_000 // len(own) if own else 0,
                "accepted_volume_ml": sum(int(r["volume_ml"] or 0) for r in accepted),
                "weighted_fat_bp": weighted_average_bp(
                    [(int(r["volume_ml"] or 0), int(r["fat_bp"] or 0)) for r in accepted]
                )
                if accepted
                else None,
                "weighted_protein_bp": weighted_average_bp(
                    [(int(r["volume_ml"] or 0), int(r["protein_bp"] or 0)) for r in accepted]
                )
                if accepted
                else None,
                "worst_somatic_cell_count": max(
                    (int(r["somatic_cell_count"] or 0) for r in own), default=0
                ),
                "worst_bacterial_count": max(
                    (int(r["bacterial_count"] or 0) for r in own), default=0
                ),
                "antibiotic_positives": sum(1 for r in own if r["antibiotic"] == "positive"),
            }
        )
    return {"period": period, "suppliers": rows, "count": len(rows)}


register("delivery_slot", Hooks(validate=_slot_validate))
