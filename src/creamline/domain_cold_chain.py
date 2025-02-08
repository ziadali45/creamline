"""Cold-chain depth rules: loggers, assessments, checks, handovers.

A logger's calibration offset corrects its readings exactly, an
excursion assessment releasing warm product must argue why, a
vehicle check's band flag matches its arithmetic, and custody of a
warm shipment cannot be confirmed. Reports in
domain_cold_chain_reports.
"""

from __future__ import annotations

import re

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
VEHICLE_BAND_MDEG = 2000
HANDOVER_LIMIT_MDEG = 8000
RELEASE_RATIONALE_MINUTES = 240


def _time_shape(field: str, value: Value) -> None:
    if not _TIME_RE.match(str(value or "")):
        raise ValidationError("cold_chain_time_shape", f"{field} {value!r} is not HH:MM")


def _logger_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    calibrated = date_of(values.get("calibrated_on"))
    due = date_of(values.get("calibration_due_on"))
    if calibrated and due and due <= calibrated:
        raise ValidationError(
            "logger_calibration_due_not_after",
            f"calibration due {due} must follow calibration on {calibrated}",
        )
    store_record = store.get("cold_store", str(values.get("cold_store")))
    if store_record["status"] == "archived" and existing is None:
        raise conflict(
            "logger_in_archived_store",
            f"cold store {store_record['code']!r} is archived; loggers belong in live stores",
        )


def _reading_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    _time_shape("recorded_at", values.get("recorded_at"))
    logger = store.get("temperature_logger", str(values.get("logger")))
    if logger["status"] == "retired" and existing is None:
        raise conflict(
            "reading_from_retired_logger",
            f"logger {logger['serial']!r} is retired; its readings are not evidence",
        )
    raw = int(values.get("temperature_mdeg") or 0)
    corrected = int(values.get("corrected_mdeg") or 0)
    offset = int(logger["offset_mdeg"] or 0)
    if corrected != raw + offset:
        raise ValidationError(
            "reading_correction_mismatch",
            f"corrected {corrected} != raw {raw} + logger offset {offset} milli-degrees",
        )
    recorded = date_of(values.get("recorded_on"))
    due = date_of(logger["calibration_due_on"])
    if recorded and due and recorded > due and logger["status"] == "active":
        raise conflict(
            "reading_past_calibration_due",
            f"logger {logger['serial']!r} calibration fell due {due}; "
            f"a reading on {recorded} needs recalibration first",
        )


def _assessment_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    excursion = store.get("temperature_excursion", str(values.get("excursion")))
    assessed = date_of(values.get("assessed_on"))
    started = date_of(excursion["started_on"])
    if assessed and started and assessed < started:
        raise ValidationError(
            "assessment_before_excursion",
            f"assessed {assessed} before the excursion started {started}",
        )
    minutes = int(values.get("minutes_above_limit") or 0)
    if (
        values.get("product_disposition") == "release"
        and minutes > RELEASE_RATIONALE_MINUTES
        and not str(values.get("rationale") or "").strip()
    ):
        raise ValidationError(
            "assessment_release_rationale_missing",
            f"releasing product after {minutes} minutes above limit needs "
            "a stated rationale; the mean kinetic temperature alone is not one",
        )
    if int(values.get("mean_kinetic_mdeg") or 0) > int(excursion["peak_mdeg"] or 0):
        raise ValidationError(
            "assessment_mkt_above_peak",
            f"mean kinetic {values.get('mean_kinetic_mdeg')} milli-degrees cannot "
            f"exceed the excursion peak {excursion['peak_mdeg']}",
        )
    if existing is None:
        rival = first_rival(
            store,
            "excursion_assessment",
            {"excursion": values.get("excursion")},
            where=lambda row: row["status"] in ("draft", "approved"),
        )
        if rival is not None:
            raise conflict(
                "assessment_already_open",
                f"assessment {rival['code']!r} already covers excursion "
                f"{excursion['code']!r}; reject it before drafting another",
            )


def _vehicle_check_validate(
    store: Store, values: dict[str, Value], existing: Record | None
) -> None:
    _time_shape("checked_at", values.get("checked_at"))
    setpoint = int(values.get("setpoint_mdeg") or 0)
    actual = int(values.get("actual_mdeg") or 0)
    inside = abs(actual - setpoint) <= VEHICLE_BAND_MDEG
    if bool(values.get("within_band")) != inside:
        verdict = "inside" if inside else "outside"
        raise ValidationError(
            "vehicle_check_band_mismatch",
            f"actual {actual} sits {verdict} the +/-{VEHICLE_BAND_MDEG} milli-degree "
            f"band around setpoint {setpoint}; the flag must say so",
        )
    vehicle = store.get("vehicle", str(values.get("vehicle")))
    if vehicle["status"] == "retired" and existing is None:
        raise conflict(
            "vehicle_check_retired_vehicle",
            f"vehicle {vehicle['registration']!r} is retired; checks belong to live fleet",
        )


def _handover_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    if (
        str(values.get("from_party") or "").strip().lower()
        == str(values.get("to_party") or "").strip().lower()
    ):
        raise ValidationError(
            "handover_same_party",
            "custody cannot pass from a party to itself; name both sides",
        )
    if values.get("status") == "disputed" and not str(values.get("dispute_note") or "").strip():
        raise ValidationError(
            "handover_dispute_note_missing", "a disputed handover states what is disputed"
        )


def _handover_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    temperature = int(record["temperature_mdeg"] or 0)
    if target == "confirmed" and temperature > HANDOVER_LIMIT_MDEG:
        raise conflict(
            "handover_too_warm_to_confirm",
            f"product handed over at {temperature} milli-degrees, above the "
            f"{HANDOVER_LIMIT_MDEG} limit; dispute it and assess the product instead",
        )
    if target == "disputed" and not str(record.get("dispute_note") or "").strip():
        raise ValidationError(
            "handover_dispute_note_missing", "record the dispute note before disputing"
        )
    if target == "resolved" and not str(record.get("dispute_note") or "").strip():
        raise ValidationError(
            "handover_dispute_note_missing",
            "resolution is recorded in the dispute note; state the outcome there",
        )


register("temperature_logger", validate=_logger_validate)
register("logger_reading", validate=_reading_validate)
register("excursion_assessment", validate=_assessment_validate)
register("vehicle_temperature_check", validate=_vehicle_check_validate)
register(
    "cold_chain_handover",
    validate=_handover_validate,
    before_transition=_handover_before_transition,
)
