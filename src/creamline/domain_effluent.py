"""Effluent consent, water balance, and utility bill rules.

A parameter holds one active discharge consent; pH states both
band edges and other parameters state only a ceiling. Results
sample inside consent validity or not at all. The water balance
identity is exact — intake is every accounted use plus the
unaccounted remainder. A utility bill verifies only when the
billed total matches contract arithmetic inside tolerance;
outside it, the bill is disputed before it is paid.
"""

from __future__ import annotations

import calendar

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import int_field, period_bounds, ratio_bp

BALANCE_USES = ("process_ml", "cip_ml", "domestic_ml", "effluent_ml")


def consent_breach(consent: Record, measured: int) -> bool:
    """Whether a result breaks its consent ceiling or pH floor."""
    if measured > int_field(consent, "limit_max"):
        return True
    limit_min = consent.get("limit_min")
    return limit_min is not None and measured < int(str(limit_min))


def consent_headroom_bp(limit_max: int, measured: int) -> int:
    """Headroom under a consent ceiling, bp of the limit; negative is breach."""
    return ratio_bp(limit_max - measured, limit_max) if limit_max else 0


def expected_bill_cents(contract: Record, period: str, units: int) -> int:
    """Contract arithmetic for one period: units plus standing charge.

    Unit price is milli-cents, so the energy part rounds half up
    to whole cents once, at the end; the standing charge counts
    every calendar day of the period.
    """
    effluent_start, effluent_end = period_bounds(period)
    days = (effluent_end - effluent_start).days + 1
    energy = (units * int_field(contract, "unit_price_milli_cents") + 500) // 1000
    return energy + days * int_field(contract, "standing_charge_cents_per_day")


def bill_variance_cents(store: Store, bill: Record) -> int:
    """Billed less expected for one utility bill, signed cents."""
    contract = store.get("energy_contract", str(bill["contract"]))
    expected = expected_bill_cents(contract, str(bill["period"]), int_field(bill, "units"))
    return int_field(bill, "billed_cents") - expected


def _consent_validate(store: Store, values: Record, existing: Record | None) -> None:
    if str(values.get("valid_to")) <= str(values.get("valid_from")):
        raise ValidationError(
            "discharge_consent_window",
            f"consent expires {values.get('valid_to')} no later than it "
            f"starts {values.get('valid_from')}",
        )
    if values.get("parameter") == "ph":
        limit_min = values.get("limit_min")
        if limit_min is None or int(str(limit_min)) >= int_field(values, "limit_max"):
            raise ValidationError(
                "discharge_consent_ph_band", "a pH consent states a lower edge below the upper edge"
            )
        if values.get("unit") != "centi_ph":
            raise ValidationError(
                "discharge_consent_unit", "pH consent limits are stated in centi-pH"
            )
    elif values.get("limit_min") is not None:
        raise ValidationError(
            "discharge_consent_limit_min",
            f"{values.get('parameter')} has a ceiling only; limit_min is the pH band edge",
        )
    if values.get("status") not in (None, "active"):
        return
    store.require_unique(
        "discharge_consent",
        {"parameter": values.get("parameter"), "status": "active"},
        "discharge_consent_already_active",
        f"an active {values.get('parameter')} discharge consent",
        existing=existing,
    )


def _result_validate(store: Store, values: Record, existing: Record | None) -> None:
    consent = store.find("discharge_consent", str(values.get("consent")))
    if consent is None:
        return
    sampled = str(values.get("sampled_on"))
    if not str(consent["valid_from"]) <= sampled <= str(consent["valid_to"]):
        raise conflict(
            "consent_result_outside_validity",
            f"sampled {sampled} outside consent {consent['code']!r} validity "
            f"{consent['valid_from']} to {consent['valid_to']}",
        )
    if consent["status"] == "revoked":
        raise conflict(
            "consent_result_revoked_consent",
            f"consent {consent['code']!r} is revoked; results cannot claim it",
        )


def _balance_validate(store: Store, values: Record, existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    accounted = sum(int_field(values, field) for field in BALANCE_USES)
    unaccounted = int_field(values, "intake_ml") - accounted
    if int_field(values, "unaccounted_ml") != unaccounted:
        raise ValidationError(
            "water_balance_identity",
            f"intake {int_field(values, 'intake_ml')}ml less accounted {accounted}ml "
            f"leaves {unaccounted}ml unaccounted, not {int_field(values, 'unaccounted_ml')}ml",
        )
    store.require_unique(
        "water_balance",
        {"period": values.get("period"), "status": "recorded"},
        "water_balance_already_recorded",
        f"a water balance for {values.get('period')}",
        existing=existing,
    )


def _bill_validate(store: Store, values: Record, existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    store.require_unique(
        "utility_bill",
        {"contract": values.get("contract"), "period": values.get("period")},
        "utility_bill_duplicate",
        f"a bill for contract {values.get('contract')!r} in {values.get('period')}",
        existing=existing,
        where=lambda row: row["status"] in ("received", "verified", "disputed"),
    )


def _bill_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "verified" or record["status"] == "disputed":
        return
    contract = store.get("energy_contract", str(record["contract"]))
    expected = expected_bill_cents(contract, str(record["period"]), int_field(record, "units"))
    variance = int_field(record, "billed_cents") - expected
    tolerance = max(100, expected // 100)
    if abs(variance) > tolerance:
        raise conflict(
            "utility_bill_variance",
            f"billed {int_field(record, 'billed_cents')}c against expected {expected}c "
            f"for {record['period']}; variance {variance}c exceeds tolerance "
            f"{tolerance}c — dispute it before verifying",
        )


def _peak_validate(store: Store, values: Record, existing: Record | None) -> None:
    store.require_unique(
        "demand_peak",
        {
            "utility": values.get("utility"),
            "occurred_on": values.get("occurred_on"),
            "status": "recorded",
        },
        "demand_peak_duplicate",
        f"a {values.get('utility')} peak on {values.get('occurred_on')}",
        existing=existing,
    )


def days_in_period(period: str) -> int:
    """Calendar days in a YYYY-MM period, leap years included."""
    year, month = (int(part) for part in period.split("-"))
    return calendar.monthrange(year, month)[1]


register("discharge_consent", validate=_consent_validate)
register("consent_result", validate=_result_validate)
register("water_balance", validate=_balance_validate)
register("utility_bill", validate=_bill_validate, before_transition=_bill_before_transition)
register("demand_peak", validate=_peak_validate)
