"""CIP validation rules: recipes, measured runs, alarms, stock counts.

A recipe states the band; a validation run's passed flag must match
concentration tolerance, temperature, contact time, and rinse pH
against that recipe exactly. Alarms clear only with an action and a
date, chemical counts reconcile signed, and recovered rinse water
is accounted to the millilitre. Reports in domain_cip_reports.
"""

from __future__ import annotations

import re

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import apply_bp, date_of

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
STOCK_SHORTAGE_TOLERANCE_BP = 200
RINSE_REUSE_TURBIDITY_LIMIT_NTU = 50


def _recipe_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    ph_min = int(values.get("rinse_ph_min_centi") or 0)
    ph_max = int(values.get("rinse_ph_max_centi") or 0)
    if ph_min > ph_max:
        raise ValidationError(
            "cip_recipe_ph_band_inverted",
            f"rinse pH band {ph_min}-{ph_max} centi-pH is inverted; no rinse could pass",
        )
    if values.get("status") != "active":
        return
    rival = first_rival(
        store,
        "cip_recipe",
        {"circuit": values.get("circuit"), "chemical": values.get("chemical"), "status": "active"},
        existing,
    )
    if rival is not None:
        raise conflict(
            "cip_recipe_already_active",
            f"recipe {rival['code']!r} already governs {values.get('chemical')} on "
            f"{values.get('circuit')}; supersede it before activating another",
        )


def validation_failures(recipe: Record, run: Record) -> list[str]:
    """Every recipe band one validation run misses, named."""
    failures: list[str] = []
    target = int(recipe["target_concentration_bp"] or 0)
    tolerance = apply_bp(target, int(recipe["tolerance_bp"] or 0))
    measured = int(run["measured_concentration_bp"] or 0)
    if not target - tolerance <= measured <= target + tolerance:
        failures.append(f"concentration {measured}bp outside {target}+/-{tolerance}bp")
    temperature = int(run["measured_temperature_mdeg"] or 0)
    if temperature < int(recipe["min_temperature_mdeg"] or 0):
        failures.append(
            f"temperature {temperature} below {recipe['min_temperature_mdeg']} milli-degrees"
        )
    contact = int(run["contact_minutes_actual"] or 0)
    if contact < int(recipe["contact_minutes"] or 0):
        failures.append(f"contact {contact}min under {recipe['contact_minutes']}min")
    rinse_ph = int(run["rinse_ph_centi"] or 0)
    if (
        not int(recipe["rinse_ph_min_centi"] or 0)
        <= rinse_ph
        <= int(recipe["rinse_ph_max_centi"] or 0)
    ):
        failures.append(
            f"rinse pH {rinse_ph} outside "
            f"{recipe['rinse_ph_min_centi']}-{recipe['rinse_ph_max_centi']} centi-pH"
        )
    return failures


def _run_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    recipe = store.get("cip_recipe", str(values.get("recipe")))
    if recipe["status"] not in ("approved", "active") and existing is None:
        raise conflict(
            "cip_recipe_not_approved",
            f"recipe {recipe['code']!r} is {recipe['status']}; validation runs "
            "measure against an approved or active recipe",
        )
    failures = validation_failures(recipe, values)
    if bool(values.get("passed")) != (not failures):
        verdict = "passes" if not failures else f"fails ({'; '.join(failures)})"
        raise ValidationError(
            "cip_validation_verdict_mismatch",
            f"run against recipe {recipe['code']!r} {verdict}; the passed flag must say so",
        )


def _alarm_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    raised_at = str(values.get("raised_at") or "")
    if not _TIME_RE.match(raised_at):
        raise ValidationError("cip_alarm_time_shape", f"raised_at {raised_at!r} is not HH:MM")
    raised = date_of(values.get("raised_on"))
    cleared = date_of(values.get("cleared_on"))
    if raised and cleared and cleared < raised:
        raise ValidationError(
            "cip_alarm_cleared_before_raised",
            f"alarm cleared {cleared} before it was raised {raised}",
        )
    if values.get("status") == "cleared":
        if not cleared:
            raise ValidationError(
                "cip_alarm_cleared_on_missing", "a cleared alarm states when it cleared"
            )
        if not str(values.get("action_taken") or "").strip():
            raise ValidationError(
                "cip_alarm_action_missing", "clearing an alarm states the action taken"
            )


def _alarm_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "cleared" and record["status"] == "raised" and record["severity"] == "critical":
        raise conflict(
            "cip_alarm_critical_unacknowledged",
            "a critical CIP alarm is acknowledged or escalated before it "
            "can clear; nobody clears what nobody has owned",
        )
    if target == "cleared" and not str(record.get("action_taken") or "").strip():
        raise ValidationError("cip_alarm_action_missing", "record the action taken before clearing")
    if target == "cleared" and not record.get("cleared_on"):
        raise ValidationError(
            "cip_alarm_cleared_on_missing", "stamp cleared_on before clearing the alarm"
        )


def _stock_check_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    counted = int(values.get("counted_ml") or 0)
    book = int(values.get("book_ml") or 0)
    variance = int(values.get("variance_ml") or 0)
    if variance != counted - book:
        raise ValidationError(
            "chemical_stock_variance_mismatch",
            f"variance {variance}ml != counted {counted}ml - book {book}ml",
        )
    lot = store.get("cip_chemical_lot", str(values.get("lot")))
    if counted > int(lot["quantity_ml"] or 0):
        raise ValidationError(
            "chemical_stock_count_exceeds_lot",
            f"counted {counted}ml from lot {lot['code']!r} delivered at "
            f"{lot['quantity_ml']}ml; the count or the lot is wrong",
        )
    shortage_bp = apply_bp(book, STOCK_SHORTAGE_TOLERANCE_BP) if book else 0
    if values.get("status") == "reconciled" and variance < -shortage_bp:
        raise conflict(
            "chemical_stock_shortage_uninvestigated",
            f"shortage {-variance}ml exceeds the {shortage_bp}ml tolerance on "
            f"book {book}ml; investigate before reconciling",
        )


def _reuse_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    recovered = int(values.get("recovered_ml") or 0)
    reused = int(values.get("reused_ml") or 0)
    discharged = int(values.get("discharged_ml") or 0)
    if reused + discharged > recovered:
        raise ValidationError(
            "rinse_reuse_exceeds_recovered",
            f"reused {reused}ml + discharged {discharged}ml exceeds "
            f"recovered {recovered}ml; water is accounted, not invented",
        )
    turbidity = int(values.get("turbidity_ntu") or 0)
    if reused and turbidity > RINSE_REUSE_TURBIDITY_LIMIT_NTU:
        raise ValidationError(
            "rinse_reuse_too_turbid",
            f"recovered water at {turbidity} NTU exceeds the "
            f"{RINSE_REUSE_TURBIDITY_LIMIT_NTU} NTU reuse limit; discharge it",
        )


def _recipe_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "active":
        return
    rival = first_rival(
        store,
        "cip_recipe",
        {"circuit": record["circuit"], "chemical": record["chemical"], "status": "active"},
        record,
    )
    if rival is not None:
        raise conflict(
            "cip_recipe_already_active",
            f"recipe {rival['code']!r} already governs {record['chemical']} on "
            f"{record['circuit']}; supersede it before activating another",
        )


def _stock_check_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "reconciled" or record["status"] == "investigated":
        return
    book = int(record["book_ml"] or 0)
    variance = int(record["variance_ml"] or 0)
    shortage_bp = apply_bp(book, STOCK_SHORTAGE_TOLERANCE_BP) if book else 0
    if variance < -shortage_bp:
        raise conflict(
            "chemical_stock_shortage_uninvestigated",
            f"shortage {-variance}ml exceeds the {shortage_bp}ml tolerance on "
            f"book {book}ml; investigate before reconciling",
        )


register("cip_recipe", validate=_recipe_validate, before_transition=_recipe_before_transition)
register("cip_validation_run", validate=_run_validate)
register("cip_alarm", validate=_alarm_validate, before_transition=_alarm_before_transition)
register(
    "chemical_stock_check",
    validate=_stock_check_validate,
    before_transition=_stock_check_before_transition,
)
register("rinse_water_reuse", validate=_reuse_validate)
