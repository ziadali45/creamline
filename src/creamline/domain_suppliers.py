"""Supplier domain rules: contract windows, slot overlaps, pricing.

Price arithmetic is exact integer work: the per-litre price adjusts
by fat/protein premiums expressed in basis points of the base price
per basis point of composition over the contract base. Composition
below base earns no premium and no penalty unless a contract says
so through its premium rates; the floor is the base price.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import count_where, due_within, grouped_by, merged_summary, pick, sorted_by
from creamline.units import apply_bp, date_of, minutes_of_day, period_bounds, weighted_average_bp


def _contract_validate(store: Store, values: Record, existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError("contract_window", f"contract ends {ends} before it starts {starts}")
    minimum = int(values.get("min_volume_ml") or 0)
    maximum = int(values.get("max_volume_ml") or 0)
    if maximum and minimum > maximum:
        raise ValidationError(
            "contract_volume", f"min volume {minimum} ml exceeds max volume {maximum} ml"
        )
    if existing is None:
        for other in store.all_records("contract", filters={"supplier": values.get("supplier")}):
            if (
                other["status"] in ("approved", "active")
                and str(other["starts_on"]) <= str(values.get("ends_on"))
                and str(other["ends_on"]) >= str(values.get("starts_on"))
            ):
                raise conflict(
                    "contract_overlap",
                    f"supplier {values.get('supplier')!r} already has approved/active "
                    f"contract {other['code']!r} overlapping this window",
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
    rows = store.all_records(
        "delivery_slot",
        filters={
            "supplier": values.get("supplier"),
            "weekday": values.get("weekday"),
            "status": "active",
        },
    )
    own_code = existing["code"] if existing else None
    for row in rows:
        code, other_start, other_end = row["code"], row["window_start"], row["window_end"]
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


def covering_contract(contracts: Iterable[Record], on: str) -> Record | None:
    """Latest-starting approved/active contract covering an ISO date.

    Pure over a batched scan: callers group contracts by supplier
    once and resolve every load in memory, never one query per load.
    """
    covering = [
        row
        for row in contracts
        if row["status"] in ("approved", "active")
        and str(row["starts_on"]) <= on <= str(row["ends_on"])
    ]
    covering.sort(key=lambda row: str(row["starts_on"]))
    return covering[-1] if covering else None


def active_contract(store: Store, supplier: str, on: date) -> Record | None:
    """The approved/active contract covering a date, if any."""
    # Exhaustive scan, never a capped page: a supplier with more
    # contracts than one page must not silently lose the covering
    # one (the store refuses past its scan bound instead).
    rows = store.all_records("contract", filters={"supplier": supplier})
    return covering_contract(rows, on.isoformat())


def paid_loads(rows: Iterable[Record]) -> list[Record]:
    """Loads that earn payment: accepted or already processed."""
    return [row for row in rows if row["status"] in ("accepted", "processed")]


def load_volume_ml(rows: Iterable[Record]) -> int:
    """Total recorded volume of a load cohort, exact millilitres."""
    return sum(int(row["volume_ml"] or 0) for row in rows)


def weighted_composition(rows: list[Record], field: str) -> int:
    """Volume-weighted fat/protein bp of a non-empty load cohort."""
    return weighted_average_bp([(int(row["volume_ml"] or 0), int(row[field] or 0)) for row in rows])


def price_cents_per_litre(contract: Record, fat_bp: int, protein_bp: int) -> int:
    """Exact per-litre price for a composition under a contract."""
    base = int(contract["base_price_cents_per_litre"] or 0)
    return base + apply_bp(base, premium_bp(contract, fat_bp, protein_bp))


def premium_bp(contract: Record, fat_bp: int, protein_bp: int) -> int:
    """Composition premium earned, bp of base price (never negative).

    Fat/protein at or below the contract base earn nothing and are
    never penalised; the earned premium is what tier analytics band.
    """
    fat_over = max(0, fat_bp - int(contract["base_fat_bp"] or 0))
    protein_over = max(0, protein_bp - int(contract["base_protein_bp"] or 0))
    return fat_over * int(contract["fat_premium_bp"] or 0) + protein_over * int(
        contract["protein_premium_bp"] or 0
    )


def expiring_contracts(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    if within_days < 0:
        raise ValidationError("invalid_window", "within-days must not be negative")
    live = [row for row in store.all_records("contract") if row["status"] in ("approved", "active")]
    rows: list[dict[str, object]] = [
        pick(row, "code", "supplier", "ends_on", "status")
        for row in due_within(live, "ends_on", today, within_days)
    ]
    return sorted_by(rows, "ends_on")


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


register("contract", validate=_contract_validate)


def _quality_row(supplier: str, own: list[Record]) -> dict[str, object]:
    accepted = paid_loads(own)
    rejected = [r for r in own if r["status"] in ("rejected", "archived")]
    return {
        "supplier": supplier,
        "loads": len(own),
        "accepted_loads": len(accepted),
        "rejected_loads": len(rejected),
        "rejection_bp": len(rejected) * 10_000 // len(own) if own else 0,
        "accepted_volume_ml": load_volume_ml(accepted),
        "weighted_fat_bp": weighted_composition(accepted, "fat_bp") if accepted else None,
        "weighted_protein_bp": weighted_composition(accepted, "protein_bp") if accepted else None,
        "worst_somatic_cell_count": max(
            (int(r["somatic_cell_count"] or 0) for r in own), default=0
        ),
        "worst_bacterial_count": max((int(r["bacterial_count"] or 0) for r in own), default=0),
        "antibiotic_positives": count_where(own, "antibiotic", "positive"),
    }


def supplier_scorecard(store: Store, period: str) -> dict[str, object]:
    """Per-supplier intake quality for a YYYY-MM period.

    Rejection rate in basis points of loads, volume-weighted fat
    and protein over accepted loads, worst somatic cell and
    bacterial counts seen, and antibiotic positives. Suppliers
    with no loads in the period are omitted, not zero-filled.
    """
    period_bounds(period)
    loads = [
        row
        for row in store.all_records("milk_intake")
        if str(row["received_on"]).startswith(period)
    ]
    by_supplier = grouped_by(loads, "supplier")
    rows = [_quality_row(supplier, by_supplier[supplier]) for supplier in sorted(by_supplier)]
    return {"period": period, "suppliers": rows, "count": len(rows)}


register("delivery_slot", validate=_slot_validate)
