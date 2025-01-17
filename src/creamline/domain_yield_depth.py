"""Yield depth: investigations, curd loss, whey quality, deviations.

The make sheet says what was planned; this module records what the
yield actually did and why. An investigation's stated variance must
match the batch record's own arithmetic, curd loss is net of
recovery, whey clears for reuse only inside its fat and pH bands,
and a deviation states planned against actual in one unit. Reports
join batches and sheets with one scan each, grouped in memory.
"""

from __future__ import annotations

from creamline.declarations import Record, Value
from creamline.domain_vats import batch_yield
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival, require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of

WHEY_REUSE_FAT_CEILING_BP = 60
WHEY_REUSE_PH_MIN_MILLI = 5800
WHEY_REUSE_PH_MAX_MILLI = 6800
INVESTIGATION_THRESHOLD_BP = 300


def _investigation_validate(
    store: Store, values: dict[str, Value], existing: Record | None
) -> None:
    batch = store.get("vat_batch", str(values.get("batch")))
    require_status(
        batch, "completed", "yield_batch_not_completed", "variance is judged on a finished batch"
    )
    figures = batch_yield(batch)
    stated = int(values.get("variance_bp") or 0)
    actual_variance = figures.get("variance_bp")
    if actual_variance is not None and stated != int(str(actual_variance)):
        raise ValidationError(
            "yield_variance_mismatch",
            f"stated variance {stated}bp does not match batch {batch['code']!r} "
            f"at {actual_variance}bp; investigate the recorded figure",
        )
    if values.get("status") == "closed" and not str(values.get("finding") or "").strip():
        raise ValidationError(
            "yield_finding_missing", "closing an investigation needs the root-cause finding"
        )
    if existing is None:
        rival = first_rival(
            store,
            "yield_investigation",
            {"batch": values.get("batch")},
            where=lambda row: row["status"] in ("open", "investigating", "escalated"),
        )
        if rival is not None:
            raise conflict(
                "yield_investigation_already_open",
                f"investigation {rival['code']!r} already covers batch {batch['code']!r}",
            )


def _investigation_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "closed" and not str(record.get("finding") or "").strip():
        raise ValidationError(
            "yield_finding_missing", "record the root-cause finding before closing"
        )


def _curd_loss_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    lost = int(values.get("lost_grams") or 0)
    recovered = int(values.get("recovered_grams") or 0)
    if recovered > lost:
        raise ValidationError(
            "curd_recovery_exceeds_loss",
            f"recovered {recovered}g cannot exceed the {lost}g lost at {values.get('stage')}",
        )
    batch = store.get("vat_batch", str(values.get("batch")))
    if batch["status"] == "abandoned":
        raise conflict(
            "curd_loss_abandoned_batch",
            f"batch {batch['code']!r} was abandoned; its loss is the whole vat, not stage records",
        )
    recorded = date_of(values.get("recorded_on"))
    started = date_of(batch["started_on"])
    if recorded and started and recorded < started:
        raise ValidationError(
            "curd_loss_before_batch",
            f"loss recorded {recorded} before batch {batch['code']!r} started {started}",
        )


def _whey_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    if values.get("disposition") != "reuse":
        return
    fat = int(values.get("fat_bp") or 0)
    if fat > WHEY_REUSE_FAT_CEILING_BP:
        raise ValidationError(
            "whey_fat_too_high_for_reuse",
            f"whey fat {fat}bp exceeds the {WHEY_REUSE_FAT_CEILING_BP}bp reuse "
            "ceiling; that fat belongs in the cheese, hold or feed the whey",
        )
    ph = int(values.get("ph_milli") or 0)
    if ph and not WHEY_REUSE_PH_MIN_MILLI <= ph <= WHEY_REUSE_PH_MAX_MILLI:
        raise ValidationError(
            "whey_ph_outside_reuse_band",
            f"whey pH {ph} milli-units is outside the reuse band "
            f"{WHEY_REUSE_PH_MIN_MILLI}-{WHEY_REUSE_PH_MAX_MILLI}",
        )


def _deviation_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    planned = int(values.get("planned_value") or 0)
    actual = int(values.get("actual_value") or 0)
    if planned == actual:
        raise ValidationError(
            "deviation_not_a_deviation",
            f"{values.get('step_name')} ran exactly to plan at {planned} "
            f"{values.get('unit')}; a deviation states a difference",
        )
    if values.get("severity") == "critical" and not str(values.get("action_taken") or "").strip():
        raise ValidationError(
            "deviation_critical_action_missing",
            "a critical deviation must state the correction applied during the make",
        )
    sheet = store.get("make_sheet", str(values.get("sheet")))
    if sheet["status"] == "verified" and existing is None:
        raise conflict(
            "deviation_sheet_verified",
            f"make sheet {sheet['code']!r} is verified; deviations belong on the "
            "sheet before sign-off, or in a yield investigation after it",
        )


def _turnaround_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    drained = date_of(values.get("drained_on"))
    cleaned = date_of(values.get("cleaned_on"))
    next_fill = date_of(values.get("next_fill_on"))
    if drained and cleaned and cleaned < drained:
        raise ValidationError(
            "turnaround_cleaned_before_drain",
            f"vat cleaned {cleaned} before it drained {drained}",
        )
    if cleaned and next_fill and next_fill < cleaned:
        raise ValidationError(
            "turnaround_fill_before_clean",
            f"vat next filled {next_fill} before cleaning finished {cleaned}",
        )
    batch = store.get("vat_batch", str(values.get("batch")))
    if str(batch["vat"]) != str(values.get("vat")):
        raise ValidationError(
            "turnaround_vat_mismatch",
            f"batch {batch['code']!r} ran in vat {batch['vat']!r}, not {values.get('vat')!r}",
        )


register(
    "yield_investigation",
    validate=_investigation_validate,
    before_transition=_investigation_before_transition,
)
register("curd_loss_record", validate=_curd_loss_validate)
register("whey_quality_sample", validate=_whey_validate)
register("make_deviation", validate=_deviation_validate)
register("vat_turnaround", validate=_turnaround_validate)
