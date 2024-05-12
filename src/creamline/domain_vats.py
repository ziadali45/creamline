"""Vat domain rules: capacity, step ordering, dosing, yield variance.

A batch cannot exceed its vat. Make steps complete in sequence.
Culture dosing checks the lot is active, in date on the dosing day,
and holds enough doses, then decrements it in the same transaction.
Yield expectation is milk volume times expected yield basis points
(one millilitre of milk is treated as one gram for yield purposes,
the standard creamery approximation, stated rather than hidden);
variance is actual against expected in basis points.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from creamline import audit as audit_log
from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.units import apply_bp, ratio_bp

if TYPE_CHECKING:
    from creamline.store import Store


def _batch_validate(store: Store, values: Record, existing: Record | None) -> None:
    vat = store.find("cheese_vat", str(values.get("vat")))
    if vat is None:
        return  # reference check reports the missing vat by name
    if vat["status"] != "active" and existing is None:
        raise conflict("vat_not_active", f"vat {values.get('vat')!r} is {vat['status']}")
    volume = int(values.get("milk_volume_ml") or 0)
    if volume > int(vat["capacity_ml"] or 0):
        raise conflict(
            "vat_capacity",
            f"batch volume {volume} ml exceeds vat {values.get('vat')!r} "
            f"capacity {vat['capacity_ml']} ml",
        )
    cheese = int(values.get("actual_cheese_grams") or 0)
    whey = int(values.get("whey_ml") or 0)
    if cheese + whey > volume and volume:
        raise ValidationError(
            "mass_balance",
            f"cheese {cheese} g plus whey {whey} ml exceeds milk in {volume} ml",
        )


def _step_validate(store: Store, values: Record, existing: Record | None) -> None:
    rows = store.all_records("make_step", filters={"sheet": str(values.get("sheet"))})
    own = existing["code"] if existing else None
    for row in rows:
        if row["code"] != own and int(row["sequence"] or 0) == int(values.get("sequence") or 0):
            raise conflict(
                "step_sequence_duplicate",
                f"sheet {values.get('sheet')!r} already has sequence "
                f"{values.get('sequence')} ({row['code']!r})",
            )


def _step_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "done":
        return
    rows = store.all_records("make_step", filters={"sheet": str(record["sheet"])})
    earlier = [
        row
        for row in rows
        if int(row["sequence"] or 0) < int(record["sequence"] or 0) and row["status"] == "pending"
    ]
    if earlier:
        names = ", ".join(
            f"{row['sequence']}:{row['step_name']}"
            for row in sorted(earlier, key=lambda row: int(row["sequence"] or 0))
        )
        raise conflict(
            "step_out_of_order",
            f"step {record['sequence']}:{record['step_name']} cannot complete "
            f"before earlier pending steps: {names}",
        )


def _dose_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    culture = store.find("starter_culture", str(values.get("culture")))
    if culture is None:
        return
    if culture["status"] != "active":
        raise conflict(
            "culture_not_active",
            f"culture {values.get('culture')!r} is {culture['status']}",
        )
    if str(values.get("dosed_on")) > str(culture["expires_on"]):
        raise conflict(
            "culture_expired",
            f"culture {values.get('culture')!r} expired {culture['expires_on']}; "
            f"cannot dose on {values.get('dosed_on')}",
        )
    if int(values.get("doses") or 0) > int(culture["doses"] or 0):
        raise conflict(
            "culture_doses_short",
            f"culture {values.get('culture')!r} holds {culture['doses']} doses; "
            f"cannot dose {values.get('doses')}",
        )


def _dose_after_create(store: Store, record: Record, actor: str) -> None:
    store.conn.execute(
        "UPDATE starter_cultures SET doses = doses - ?, version = version + 1, "
        "updated_at = ? WHERE code = ?",
        (int(record["doses"] or 0), audit_log.now_iso(), record["culture"]),
    )
    audit_log.append_entry(
        store.conn,
        actor,
        "culture_dosed",
        "starter_culture",
        str(record["culture"]),
        f"{record['doses']} doses into {record['batch']}",
    )


def expected_cheese_grams(batch: Record) -> int:
    return apply_bp(int(batch["milk_volume_ml"] or 0), int(batch["expected_yield_bp"] or 0))


def batch_yield(batch: Record) -> dict[str, object]:
    expected = expected_cheese_grams(batch)
    actual = int(batch["actual_cheese_grams"] or 0)
    result: dict[str, object] = {
        "batch": batch["code"],
        "cheese_style": batch["cheese_style"],
        "milk_volume_ml": batch["milk_volume_ml"],
        "expected_yield_bp": batch["expected_yield_bp"],
        "expected_cheese_grams": expected,
        "actual_cheese_grams": actual,
        "whey_ml": batch["whey_ml"],
    }
    if actual and expected:
        result["actual_yield_bp"] = ratio_bp(actual, int(batch["milk_volume_ml"] or 1))
        result["variance_bp"] = ratio_bp(actual - expected, expected)
    return result


def vats_summary(store: Store) -> dict[str, object]:
    batches = store.all_records("vat_batch")
    completed = [row for row in batches if row["status"] == "completed"]
    return {
        "vats_by_status": store.count_by_status("cheese_vat"),
        "batches_by_status": store.count_by_status("vat_batch"),
        "completed_batches": len(completed),
        "cheese_grams_completed": sum(int(row["actual_cheese_grams"] or 0) for row in completed),
        "whey_ml_completed": sum(int(row["whey_ml"] or 0) for row in completed),
    }


register("vat_batch", Hooks(validate=_batch_validate))
register("make_step", Hooks(validate=_step_validate, before_transition=_step_transition))
register("culture_dose", Hooks(validate=_dose_validate, after_create=_dose_after_create))
