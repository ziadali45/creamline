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

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.ordering import check_earlier_settled, check_sequence_unique
from creamline.summaries import merged_summary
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
    store.adjust(
        "brine_batch",
        str(record["brine"]),
        {},
        actor,
        action="brine_reused",
        detail=f"immersion {record['code']}",
        increments={"reuse_count": 1},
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
    return merged_summary(
        store,
        {
            "wheels_moulded": sum(int(row["mould_count"] or 0) for row in runs),
            "immersed_now": [
                {"code": row["code"], "run": row["run"], "due_on": immersion_due_on(row)}
                for row in immersions
            ],
        },
        runs="moulding_run",
        brine="brine_batch",
    )


register("moulding_run", Hooks(validate=_run_validate))
register("press_cycle", Hooks(validate=_cycle_validate, before_transition=_cycle_transition))

BRINE_TARGET_BP = 2000


def salt_needed_grams(volume_ml: int, current_bp: int, target_bp: int = BRINE_TARGET_BP) -> int:
    """Salt to restore brine strength, exact integer grams.

    Concentration basis points read as grams per litre x 10
    (2000 bp = 20% = 200 g/L), so the deficit over the tank
    volume is volume_ml x deficit_bp / 10000 grams, rounded up
    so the tank reaches target rather than falling a gram short.
    """
    deficit = target_bp - current_bp
    if deficit <= 0:
        return 0
    return (volume_ml * deficit + 9_999) // 10_000


def brine_health(store: Store) -> dict[str, object]:
    """Latest test per active brine tank with salt correction."""
    latest: dict[str, Record] = {}
    for row in store.all_records("brine_test", filters={"status": "recorded"}):
        brine = str(row["brine"])
        current = latest.get(brine)
        if current is None or str(row["tested_on"]) > str(current["tested_on"]):
            latest[brine] = row
    tanks: list[dict[str, object]] = []
    for tank in store.all_records("brine_batch", filters={"status": "active"}):
        test = latest.get(str(tank["code"]))
        concentration = (
            int(test["concentration_bp"] or 0)
            if test is not None
            else int(tank["concentration_bp"] or 0)
        )
        tanks.append(
            {
                "brine": tank["code"],
                "name": tank["name"],
                "volume_ml": tank["volume_ml"],
                "concentration_bp": concentration,
                "tested_on": test["tested_on"] if test is not None else None,
                "in_band": 1600 <= concentration <= 2600,
                "salt_needed_grams": salt_needed_grams(int(tank["volume_ml"] or 0), concentration),
                "reuse_count": tank["reuse_count"],
                "max_reuses": tank["max_reuses"],
                "reuses_remaining": int(tank["max_reuses"] or 0) - int(tank["reuse_count"] or 0),
            }
        )
    tanks.sort(key=lambda row: str(row["brine"]))
    return {
        "target_bp": BRINE_TARGET_BP,
        "tanks": tanks,
        "out_of_band": [str(row["brine"]) for row in tanks if not row["in_band"]],
    }


register(
    "brine_immersion",
    Hooks(
        validate=_immersion_validate,
        after_create=_immersion_after_create,
        before_transition=_immersion_transition,
    ),
)
