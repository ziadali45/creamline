"""Supplier pricing and statement rules.

Price schedules price a supplier over a dated window; approval
refuses overlap with another approved schedule so one approved
price covers any day. Transport levies, payment forecasts, and
supplier statements reconcile to the cent or refuse. Contract
renewals start after the current term, name its supplier, and
stand as the only live proposal for that contract.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.errors import ValidationError
from creamline.guards import require_unique
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of, period_bounds

LIVE_STATEMENT = ("draft", "issued", "acknowledged", "disputed")


def _int(values: Record, field: str) -> int:
    return int(str(values.get(field) or 0))


def _window(values: Record, start: str, end: str, code: str, label: str) -> None:
    first, last = date_of(values.get(start)), date_of(values.get(end))
    if first and last and first > last:
        raise ValidationError(code, f"{label} runs {first} to {last}, ending before it starts")


def _schedule_overlap(store: Store, values: Record, existing: Record | None) -> None:
    start, end = str(values.get("effective_from")), str(values.get("effective_to"))
    require_unique(
        store,
        "price_schedule",
        {"supplier": values.get("supplier"), "status": "approved"},
        existing,
        "price_schedule_overlap",
        f"an approved price schedule for {values.get('supplier')!r} overlapping {start} to {end}",
        where=lambda row: str(row["effective_from"]) <= end and start <= str(row["effective_to"]),
    )


def _schedule_validate(store: Store, values: Record, existing: Record | None) -> None:
    _window(values, "effective_from", "effective_to", "price_schedule_window", "price schedule")
    if values.get("status") == "approved":
        _schedule_overlap(store, values, existing)


def _schedule_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "approved":
        _schedule_overlap(store, record, record)


def _levy_validate(store: Store, values: Record, existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    expected = (
        _int(values, "loads") * _int(values, "distance_km") * _int(values, "rate_cents_per_load_km")
    )
    if _int(values, "amount_cents") != expected:
        raise ValidationError(
            "transport_levy_unreconciled",
            f"amount {_int(values, 'amount_cents')} != {expected} for "
            f"{_int(values, 'loads')} loads over {_int(values, 'distance_km')}km "
            f"at {_int(values, 'rate_cents_per_load_km')}c per load-km",
        )


def _forecast_validate(store: Store, values: Record, existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    expected = (
        _int(values, "forecast_volume_ml") * _int(values, "price_cents_per_litre") + 500
    ) // 1000
    if _int(values, "forecast_cents") != expected:
        raise ValidationError(
            "payment_forecast_unreconciled",
            f"forecast {_int(values, 'forecast_cents')} != {expected} for "
            f"{_int(values, 'forecast_volume_ml')}ml at "
            f"{_int(values, 'price_cents_per_litre')}c/litre",
        )
    if values.get("status") != "void":
        require_unique(
            store,
            "payment_forecast",
            {
                "supplier": values.get("supplier"),
                "period": values.get("period"),
                "basis": values.get("basis"),
                "status": "recorded",
            },
            existing,
            "payment_forecast_duplicate",
            f"a {values.get('basis')} forecast for {values.get('supplier')!r} "
            f"in {values.get('period')}",
        )


def _statement_validate(store: Store, values: Record, existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    closing = (
        _int(values, "opening_cents")
        + _int(values, "gross_cents")
        - _int(values, "deductions_cents")
        + _int(values, "bonuses_cents")
        - _int(values, "levies_cents")
        - _int(values, "paid_cents")
    )
    if _int(values, "closing_cents") != closing:
        raise ValidationError(
            "supplier_statement_unreconciled",
            f"closing {_int(values, 'closing_cents')} != {closing} from opening "
            f"{_int(values, 'opening_cents')} + gross {_int(values, 'gross_cents')} "
            f"- deductions {_int(values, 'deductions_cents')} + bonuses "
            f"{_int(values, 'bonuses_cents')} - levies {_int(values, 'levies_cents')} "
            f"- paid {_int(values, 'paid_cents')}",
        )
    if values.get("status") in (None, *LIVE_STATEMENT):
        require_unique(
            store,
            "supplier_statement",
            {"supplier": values.get("supplier"), "period": values.get("period")},
            existing,
            "supplier_statement_duplicate",
            f"a live statement for {values.get('supplier')!r} in {values.get('period')}",
            where=lambda row: row["status"] in LIVE_STATEMENT,
        )


def _renewal_validate(store: Store, values: Record, existing: Record | None) -> None:
    _window(values, "proposed_starts_on", "proposed_ends_on", "contract_renewal_window", "renewal")
    contract = store.find("contract", str(values.get("contract")))
    if contract is None:
        raise ValidationError(
            "contract_renewal_contract_missing",
            f"contract {values.get('contract')!r} does not stand to renew",
        )
    if str(contract["supplier"]) != str(values.get("supplier")):
        raise ValidationError(
            "contract_renewal_supplier_mismatch",
            f"contract {contract['code']!r} belongs to {contract['supplier']!r}, "
            f"not {values.get('supplier')!r}",
        )
    starts, ends = date_of(values.get("proposed_starts_on")), date_of(contract["ends_on"])
    if starts and ends and starts <= ends:
        raise ValidationError(
            "contract_renewal_before_contract_end",
            f"renewal starts {starts} but contract {contract['code']!r} runs to {ends}",
        )
    if values.get("status") in (None, "proposed"):
        require_unique(
            store,
            "contract_renewal",
            {"contract": values.get("contract"), "status": "proposed"},
            existing,
            "contract_renewal_duplicate",
            f"a live renewal proposal for contract {values.get('contract')!r}",
        )


register(
    "price_schedule",
    validate=_schedule_validate,
    before_transition=_schedule_before_transition,
)
register("transport_levy", validate=_levy_validate)
register("payment_forecast", validate=_forecast_validate)
register("supplier_statement", validate=_statement_validate)
register("contract_renewal", validate=_renewal_validate)
