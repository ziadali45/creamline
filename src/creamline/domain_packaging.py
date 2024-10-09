"""Packaging domain rules: label spoilage, lot expiry, pallet totals.

Labels may exceed packed units by five percent for spoilage and no
more. A finished lot expires after it was packed, and its expiry
must match packed date plus the run's shelf life when the run is
known, so shelf-life claims cannot drift between records. Pallet
units summed over a lot cannot exceed the lot's units.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import date_of, ratio_bp

if TYPE_CHECKING:
    from creamline.store import Store

LABEL_SPOILAGE_BP = 500


def _label_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    run = store.find("packaging_run", str(values.get("run")))
    if run is None:
        return
    units = int(run["units"] or 0)
    allowed = units + -(-units * LABEL_SPOILAGE_BP // 10000)
    if int(values.get("label_count") or 0) > allowed:
        raise conflict(
            "label_overprint",
            f"{values.get('label_count')} labels for run {values.get('run')!r} "
            f"of {units} units exceeds the 5% spoilage allowance ({allowed})",
        )


def _lot_validate(store: Store, values: Record, existing: Record | None) -> None:
    packed, expires = date_of(values.get("packed_on")), date_of(values.get("expires_on"))
    if packed and expires and expires <= packed:
        raise ValidationError("lot_expiry", f"lot expires {expires} on or before packed {packed}")
    run = store.find("packaging_run", str(values.get("run")))
    if run is not None and packed and expires:
        expected = packed + timedelta(days=int(run["shelf_life_days"] or 0))
        if expires != expected:
            raise ValidationError(
                "lot_expiry_mismatch",
                f"expiry {expires} does not match packed {packed} plus run "
                f"shelf life {run['shelf_life_days']} days ({expected})",
            )
        if int(values.get("units") or 0) > int(run["units"] or 0):
            raise conflict(
                "lot_exceeds_run",
                f"lot units {values.get('units')} exceed run "
                f"{values.get('run')!r} units {run['units']}",
            )


def _pallet_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    lot = store.find("finished_lot", str(values.get("lot")))
    if lot is None:
        return
    already = store.conn.execute(
        "SELECT COALESCE(SUM(units), 0) FROM pallets WHERE lot = ? AND status = 'stored'",
        (values.get("lot"),),
    ).fetchone()[0]
    if int(already) + int(values.get("units") or 0) > int(lot["units"] or 0):
        raise conflict(
            "pallet_exceeds_lot",
            f"lot {values.get('lot')!r} holds {lot['units']} units; {already} "
            f"already palletised, cannot add {values.get('units')}",
        )


def expiring_lots(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    if within_days < 0:
        raise ValidationError("invalid_window", "within-days must not be negative")
    horizon = (today + timedelta(days=within_days)).isoformat()
    rows: list[dict[str, object]] = [
        {
            "code": row["code"],
            "product_name": row["product_name"],
            "units": row["units"],
            "expires_on": row["expires_on"],
            "value_cents": int(row["units"] or 0) * int(row["unit_price_cents"] or 0),
        }
        for row in store.all_records("finished_lot", filters={"status": "available"})
        if str(row["expires_on"]) <= horizon
    ]
    return sorted(rows, key=lambda row: str(row["expires_on"]))


def packaging_summary(store: Store, today: date) -> dict[str, object]:
    lots = store.all_records("finished_lot", filters={"status": "available"})
    return merged_summary(
        store,
        {
            "available_units": sum(int(row["units"] or 0) for row in lots),
            "available_value_cents": sum(
                int(row["units"] or 0) * int(row["unit_price_cents"] or 0) for row in lots
            ),
            "expiring_within_14_days": expiring_lots(store, today, 14),
        },
        runs="packaging_run",
        lots="finished_lot",
    )


register("label_batch", Hooks(validate=_label_validate))
register("finished_lot", Hooks(validate=_lot_validate))


def _pallet_movement_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    if values.get("from_location") == values.get("to_location"):
        raise conflict("movement_same_location", "a pallet movement needs two locations")
    pallet = store.find("pallet", str(values.get("pallet")))
    if pallet is None:
        return
    if pallet["status"] != "stored":
        raise conflict(
            "pallet_not_stored",
            f"pallet {pallet['code']!r} is {pallet['status']}",
        )
    if pallet["location"] != values.get("from_location"):
        raise conflict(
            "pallet_not_at_location",
            f"pallet {pallet['code']!r} sits at {pallet['location']!r}, "
            f"not {values.get('from_location')!r}",
        )


def _pallet_movement_after_create(store: Store, record: Record, actor: str) -> None:
    store.adjust(
        "pallet",
        str(record["pallet"]),
        {"location": record["to_location"]},
        actor,
        action="pallet_moved",
        detail=f"{record['from_location']} to {record['to_location']}",
    )


def _pallet_movement_before_transition(
    store: Store, record: Record, target: str, actor: str
) -> None:
    if target != "void":
        return
    pallet = store.get("pallet", str(record["pallet"]))
    if pallet["location"] != record["to_location"]:
        raise conflict(
            "movement_superseded",
            f"pallet {pallet['code']!r} now sits at {pallet['location']!r}; "
            "this movement no longer describes its position",
        )
    store.adjust(
        "pallet",
        str(record["pallet"]),
        {"location": record["from_location"]},
        actor,
        action="pallet_movement_voided",
        detail=str(record["code"]),
    )


def pallet_locations(store: Store) -> dict[str, object]:
    """Stored pallets grouped by location with unit totals."""
    locations: dict[str, dict[str, int]] = {}
    for row in store.all_records("pallet", filters={"status": "stored"}):
        cell = locations.setdefault(str(row["location"]), {"pallets": 0, "units": 0})
        cell["pallets"] += 1
        cell["units"] += int(row["units"] or 0)
    return {
        "locations": dict(sorted(locations.items())),
        "total_pallets": sum(cell["pallets"] for cell in locations.values()),
        "total_units": sum(cell["units"] for cell in locations.values()),
    }


register("pallet", Hooks(validate=_pallet_validate))


def _label_reprint_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    batch = store.find("label_batch", str(values.get("label_batch")))
    if batch is None:
        return
    if batch["status"] == "void":
        raise conflict(
            "label_batch_void",
            f"label batch {batch['code']!r} is void; print a new batch",
        )
    reprinted_on = date_of(values.get("reprinted_on"))
    printed_on = date_of(batch["printed_on"])
    if reprinted_on and printed_on and reprinted_on < printed_on:
        raise ValidationError(
            "reprint_before_print",
            f"reprinted {reprinted_on} before batch {batch['code']!r} was printed {printed_on}",
        )
    already = sum(
        int(row["units"] or 0)
        for row in store.all_records(
            "label_reprint",
            filters={"label_batch": batch["code"], "status": "recorded"},
        )
    )
    if already + int(values.get("units") or 0) > int(batch["label_count"] or 0):
        raise conflict(
            "label_reprint_exceeds_batch",
            f"batch {batch['code']!r} printed {batch['label_count']} labels; "
            f"{already} already reprinted, cannot reprint "
            f"{values.get('units')} more",
        )


def label_reprints(store: Store) -> dict[str, object]:
    """Reprint pressure per label batch, worst first.

    A batch whose reprints approach its original count signals
    a printer or template problem, not bad luck; the basis
    point share makes that visible across batch sizes. Voided
    reprints and batches with none are omitted.
    """
    by_batch: dict[str, dict[str, object]] = {}
    by_reason: dict[str, int] = {}
    for row in store.all_records("label_reprint", filters={"status": "recorded"}):
        units = int(row["units"] or 0)
        by_reason[str(row["reason"])] = by_reason.get(str(row["reason"]), 0) + units
        cell = by_batch.setdefault(str(row["label_batch"]), {"reprinted_units": 0, "reprints": 0})
        cell["reprinted_units"] = int(str(cell["reprinted_units"])) + units
        cell["reprints"] = int(str(cell["reprints"])) + 1
    batches: list[dict[str, object]] = []
    for code, cell in by_batch.items():
        batch = store.get("label_batch", code)
        original = int(batch["label_count"] or 0)
        reprinted = int(str(cell["reprinted_units"]))
        batches.append(
            {
                "label_batch": code,
                "run": batch["run"],
                "status": batch["status"],
                "original_labels": original,
                "reprinted_units": reprinted,
                "reprints": cell["reprints"],
                "reprint_bp": ratio_bp(reprinted, original) if original else 0,
                "headroom_units": original - reprinted,
            }
        )
    batches.sort(key=lambda row: (-int(str(row["reprint_bp"])), str(row["label_batch"])))
    return {
        "batches": batches,
        "by_reason": dict(sorted(by_reason.items())),
        "total_reprinted_units": sum(by_reason.values()),
        "batches_with_reprints": len(batches),
    }


register(
    "pallet_movement",
    Hooks(
        validate=_pallet_movement_validate,
        after_create=_pallet_movement_after_create,
        before_transition=_pallet_movement_before_transition,
    ),
)

register("label_reprint", Hooks(validate=_label_reprint_validate))
