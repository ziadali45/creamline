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

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.ordering import check_earlier_settled, check_sequence_unique
from creamline.store_api import Store
from creamline.summaries import merged_summary, period_report, period_rows, pick, sorted_codes
from creamline.units import apply_bp, period_bounds, ratio_bp


def _batch_validate(store: Store, values: Record, existing: Record | None) -> None:
    vat = store.find("cheese_vat", str(values.get("vat")))
    if vat is None:
        return  # reference check reports the missing vat by name
    if existing is None:
        require_status(vat, "active", "vat_not_active")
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
            "mass_balance", f"cheese {cheese} g plus whey {whey} ml exceeds milk in {volume} ml"
        )


def _step_validate(store: Store, values: Record, existing: Record | None) -> None:
    check_sequence_unique(store, "make_step", "sheet", values, existing)


def _step_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "done":
        check_earlier_settled(store, "make_step", "sheet", record)


def _dose_validate(store: Store, values: Record) -> None:
    culture = store.find("starter_culture", str(values.get("culture")))
    if culture is None:
        return
    require_status(culture, "active", "culture_not_active")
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
    store.adjust(
        "starter_culture",
        str(record["culture"]),
        {},
        actor,
        "culture_dosed",
        f"{record['doses']} doses into {record['batch']}",
        increments={"doses": -int(record["doses"] or 0)},
    )


def expected_cheese_grams(batch: Record) -> int:
    return apply_bp(int(batch["milk_volume_ml"] or 0), int(batch["expected_yield_bp"] or 0))


def batch_yield(batch: Record) -> dict[str, object]:
    expected = expected_cheese_grams(batch)
    actual = int(batch["actual_cheese_grams"] or 0)
    vats_result: dict[str, object] = {
        "batch": batch["code"],
        **pick(batch, "cheese_style", "milk_volume_ml", "expected_yield_bp"),
        "expected_cheese_grams": expected,
        "actual_cheese_grams": actual,
        "whey_ml": batch["whey_ml"],
    }
    if actual and expected:
        vats_result["actual_yield_bp"] = ratio_bp(actual, int(batch["milk_volume_ml"] or 1))
        vats_result["variance_bp"] = ratio_bp(actual - expected, expected)
    return vats_result


def vats_summary(store: Store) -> dict[str, object]:
    vats_batches = store.all_records("vat_batch")
    completed = [row for row in vats_batches if row["status"] == "completed"]
    return merged_summary(
        store,
        {
            "completed_batches": len(completed),
            "cheese_grams_completed": sum(
                int(row["actual_cheese_grams"] or 0) for row in completed
            ),
            "whey_ml_completed": sum(int(row["whey_ml"] or 0) for row in completed),
        },
        vats="cheese_vat",
        batches="vat_batch",
    )


register("vat_batch", validate=_batch_validate)
register("make_step", validate=_step_validate, before_transition=_step_transition)


def yield_variance(store: Store, period: str) -> dict[str, object]:
    """Completed-batch yield variance for a YYYY-MM period by style.

    Expected cheese applies each batch's expected yield basis
    points to its milk volume; variance is actual against
    expected in basis points, signed. The worst batch by absolute
    variance is named so investigation starts from evidence.
    """
    period_bounds(period)
    vats_batches = [
        row
        for row in store.all_records("vat_batch", filters={"status": "completed"})
        if str(row["started_on"]).startswith(period) and int(row["actual_cheese_grams"] or 0) > 0
    ]
    styles: dict[str, dict[str, int]] = {}
    worst: dict[str, object] | None = None
    for row in vats_batches:
        expected = expected_cheese_grams(row)
        actual = int(row["actual_cheese_grams"] or 0)
        cell = styles.setdefault(
            str(row["cheese_style"]),
            {"batches": 0, "milk_volume_ml": 0, "expected_grams": 0, "actual_grams": 0},
        )
        cell["batches"] += 1
        cell["milk_volume_ml"] += int(row["milk_volume_ml"] or 0)
        cell["expected_grams"] += expected
        cell["actual_grams"] += actual
        variance = ratio_bp(actual - expected, expected) if expected else 0
        if worst is None or abs(variance) > abs(int(str(worst["variance_bp"]))):
            worst = {
                "batch": row["code"],
                "cheese_style": row["cheese_style"],
                "expected_grams": expected,
                "actual_grams": actual,
                "variance_bp": variance,
            }
    by_style: dict[str, dict[str, object]] = {}
    for style, cell in sorted(styles.items()):
        by_style[style] = {
            **cell,
            "variance_bp": ratio_bp(
                cell["actual_grams"] - cell["expected_grams"], cell["expected_grams"]
            )
            if cell["expected_grams"]
            else 0,
            "actual_yield_bp": ratio_bp(cell["actual_grams"], cell["milk_volume_ml"])
            if cell["milk_volume_ml"]
            else 0,
        }
    total_expected = sum(cell["expected_grams"] for cell in styles.values())
    total_actual = sum(cell["actual_grams"] for cell in styles.values())
    yield_variance_figures: dict[str, object] = {
        "completed_batches": len(vats_batches),
        "by_style": by_style,
        "expected_grams": total_expected,
        "actual_grams": total_actual,
        "variance_bp": ratio_bp(total_actual - total_expected, total_expected)
        if total_expected
        else 0,
        "worst_batch": worst,
    }
    return period_report(period, **yield_variance_figures)


register("culture_dose", validate_create=_dose_validate, after_create=_dose_after_create)


def completed_batch_totals(store: Store, period: str) -> dict[str, object]:
    """Completed batches started in a period: milk in, cheese out.

    ``vat_batch`` has no completed_on field, so period membership
    uses started_on; intensity reports share this denominator
    rather than each restating which batches count.
    """
    vats_batches = period_rows(
        store, "vat_batch", "started_on", period, only_statuses=("completed",)
    )
    return {
        "completed_batches": len(vats_batches),
        "batch_codes": sorted_codes(vats_batches),
        "milk_ml": sum(int(row["milk_volume_ml"] or 0) for row in vats_batches),
        "cheese_grams": sum(int(row["actual_cheese_grams"] or 0) for row in vats_batches),
        "basis": "completed vat_batch rows by started_on in period (no completed_on field)",
    }
