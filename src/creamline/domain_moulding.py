"""Moulding domain rules: mass reconciliation, brine band and reuse.

Wheel count times target weight must reconcile with total mass
within 50 g per wheel of trimming tolerance, and the total cannot
exceed the batch's recorded cheese mass when that is known. Brine
immersion requires an active batch in the 16-26% concentration band
inside its reuse limit; each immersion consumes one reuse in the
same transaction. Removal needs a removal date on or after the
immersion date.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline import audit as audit_log
from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.ordering import check_earlier_settled, check_sequence_unique
from creamline.units import date_of

if TYPE_CHECKING:
    from creamline.store import Store

BRINE_MIN_BP = 1600
BRINE_MAX_BP = 2600
TRIM_TOLERANCE_GRAMS_PER_WHEEL = 50


def _run_validate(store: Store, values: Record, existing: Record | None) -> None:
    count = int(values.get("mould_count") or 0)
    wheel = int(values.get("wheel_weight_grams") or 0)
    total = int(values.get("total_grams") or 0)
    if abs(count * wheel - total) > count * TRIM_TOLERANCE_GRAMS_PER_WHEEL:
        raise ValidationError(
            "moulding_mass_mismatch",
            f"{count} wheels at {wheel} g is {count * wheel} g, not {total} g "
            f"(tolerance {TRIM_TOLERANCE_GRAMS_PER_WHEEL} g per wheel)",
        )
    batch = store.find("vat_batch", str(values.get("batch")))
    if batch is not None:
        actual = int(batch["actual_cheese_grams"] or 0)
        if actual and total > actual:
            raise conflict(
                "moulding_exceeds_batch",
                f"total {total} g exceeds batch {values.get('batch')!r} actual cheese {actual} g",
            )


def _cycle_validate(store: Store, values: Record, existing: Record | None) -> None:
    check_sequence_unique(store, "press_cycle", "run", values, existing)


def _cycle_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "done":
        check_earlier_settled(store, "press_cycle", "run", record, label_field="pressure_kpa")


def _immersion_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    brine = store.find("brine_batch", str(values.get("brine")))
    if brine is None:
        return
    if brine["status"] != "active":
        raise conflict("brine_not_active", f"brine {values.get('brine')!r} is {brine['status']}")
    concentration = int(brine["concentration_bp"] or 0)
    if not BRINE_MIN_BP <= concentration <= BRINE_MAX_BP:
        raise conflict(
            "brine_concentration",
            f"brine {values.get('brine')!r} at {concentration} bp is outside "
            f"the {BRINE_MIN_BP}-{BRINE_MAX_BP} bp band",
        )
    if int(brine["reuse_count"] or 0) >= int(brine["max_reuses"] or 0):
        raise conflict(
            "brine_spent",
            f"brine {values.get('brine')!r} has used {brine['reuse_count']} of "
            f"{brine['max_reuses']} reuses",
        )
    run = store.find("moulding_run", str(values.get("run")))
    if run is not None and int(values.get("wheel_count") or 0) > int(run["mould_count"] or 0):
        raise conflict(
            "immersion_exceeds_run",
            f"cannot immerse {values.get('wheel_count')} wheels from run "
            f"{values.get('run')!r} of {run['mould_count']} moulds",
        )


def _immersion_after_create(store: Store, record: Record, actor: str) -> None:
    store.conn.execute(
        "UPDATE brine_batches SET reuse_count = reuse_count + 1, "
        "version = version + 1, updated_at = ? WHERE code = ?",
        (audit_log.now_iso(), record["brine"]),
    )
    audit_log.append_entry(
        store.conn,
        actor,
        "brine_reused",
        "brine_batch",
        str(record["brine"]),
        f"immersion {record['code']}",
    )


def _immersion_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "removed":
        return
    removed = date_of(record.get("removed_on"))
    immersed = date_of(record.get("immersed_on"))
    if removed is None:
        raise conflict(
            "removal_date_required",
            f"immersion {record['code']!r} needs removed_on set before removal",
        )
    if immersed and removed < immersed:
        raise ValidationError(
            "removal_before_immersion",
            f"removed {removed} before immersed {immersed}",
        )


def immersion_due_on(record: Record) -> str:
    immersed = date_of(record.get("immersed_on")) or date.today()
    days = -(-int(record["planned_hours"] or 0) // 24)
    return (immersed + timedelta(days=days)).isoformat()


def moulding_summary(store: Store) -> dict[str, object]:
    runs = store.all_records("moulding_run")
    immersions = store.all_records("brine_immersion", filters={"status": "immersed"})
    return {
        "runs_by_status": store.count_by_status("moulding_run"),
        "wheels_moulded": sum(int(row["mould_count"] or 0) for row in runs),
        "brine_by_status": store.count_by_status("brine_batch"),
        "immersed_now": [
            {"code": row["code"], "run": row["run"], "due_on": immersion_due_on(row)}
            for row in immersions
        ],
    }


register("moulding_run", Hooks(validate=_run_validate))
register("press_cycle", Hooks(validate=_cycle_validate, before_transition=_cycle_transition))
register(
    "brine_immersion",
    Hooks(
        validate=_immersion_validate,
        after_create=_immersion_after_create,
        before_transition=_immersion_transition,
    ),
)
