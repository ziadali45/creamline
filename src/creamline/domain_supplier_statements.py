"""Supplier pricing and statement rules and reports.

Schedule approval refuses overlap with another approved schedule;
levies, forecasts, and statements reconcile to the cent or refuse;
renewals start after the current term as its only live proposal.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.errors import ValidationError
from creamline.guards import require_unique
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import as_of_report, grouped_by, period_report, pick, sum_by
from creamline.units import date_of, period_bounds, ratio_bp

LIVE_STATEMENT = ("draft", "issued", "acknowledged", "disputed")
_SCHEDULE_ROW = (
    "supplier",
    "effective_from",
    "effective_to",
    "base_price_cents_per_litre",
    "fat_premium_bp",
    "protein_premium_bp",
    "seasonal_adjustment_bp",
)
_STATEMENT_ROW = (
    "supplier",
    "status",
    "opening_cents",
    "gross_cents",
    "deductions_cents",
    "bonuses_cents",
    "levies_cents",
    "paid_cents",
    "closing_cents",
)
_TOTALS = (
    "gross_cents",
    "line_gross_cents",
    "gross_variance_cents",
    "levies_cents",
    "levy_total_cents",
    "paid_cents",
    "closing_cents",
)


def _int(values: Record, field: str) -> int:
    return int(str(values.get(field) or 0))


def _window(values: Record, start: str, end: str, code: str, label: str) -> None:
    first, last = date_of(values.get(start)), date_of(values.get(end))
    if first and last and first > last:
        raise ValidationError(code, f"{label} runs {first} to {last}, ending before it starts")


def _reconcile(code: str, label: str, actual: int, expected: int, detail: str) -> None:
    if actual != expected:
        raise ValidationError(code, f"{label} {actual} != {expected} {detail}")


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


def _schedule_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "approved":
        _schedule_overlap(store, record, record)


def _levy_validate(store: Store, values: Record, existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    loads, distance = _int(values, "loads"), _int(values, "distance_km")
    rate = _int(values, "rate_cents_per_load_km")
    amount, expected = _int(values, "amount_cents"), loads * distance * rate
    detail = f"for {loads} loads over {distance}km at {rate}c/load-km"
    _reconcile("transport_levy_unreconciled", "amount", amount, expected, detail)


def _forecast_validate(store: Store, values: Record, existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    volume, price = _int(values, "forecast_volume_ml"), _int(values, "price_cents_per_litre")
    actual, expected = _int(values, "forecast_cents"), (volume * price + 500) // 1000
    detail = f"for {volume}ml at {price}c/litre"
    _reconcile("payment_forecast_unreconciled", "forecast", actual, expected, detail)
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
    parts = {
        name: _int(values, f"{name}_cents")
        for name in ("opening", "gross", "deductions", "bonuses", "levies", "paid")
    }
    closing = sum(s * v for s, v in zip((1, 1, -1, 1, -1, -1), parts.values(), strict=True))
    actual, detail = _int(values, "closing_cents"), f"from {parts}"
    _reconcile("supplier_statement_unreconciled", "closing", actual, closing, detail)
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


def price_schedule_report(store: Store, today: date) -> dict[str, object]:
    """Current approved schedule per supplier, expiry watch, gaps."""
    approved = [row for row in store.all_records("price_schedule") if row["status"] == "approved"]
    day, horizon = today.isoformat(), (today + timedelta(days=30)).isoformat()
    current = {
        str(row["supplier"]): row
        for row in approved
        if str(row["effective_from"]) <= day <= str(row["effective_to"])
    }
    expiring = [row for row in approved if day <= str(row["effective_to"]) <= horizon]
    expiring.sort(key=lambda row: str(row["effective_to"]))
    seasonal = [_int(row, "seasonal_adjustment_bp") for row in current.values()]
    suppliers = store.all_records("supplier", filters={"status": "active"})
    active = [str(row["code"]) for row in suppliers]
    return as_of_report(
        today,
        current=[
            {"schedule": row["code"], **pick(row, *_SCHEDULE_ROW)}
            for _, row in sorted(current.items())
        ],
        current_count=len(current),
        expiring=[
            {
                "schedule": row["code"],
                **pick(row, "supplier", "effective_to"),
                "days_left": ((date_of(row["effective_to"]) or today) - today).days,
            }
            for row in expiring
        ],
        active_without_schedule=sorted(code for code in active if code not in current),
        seasonal_min_bp=min(seasonal, default=0),
        seasonal_max_bp=max(seasonal, default=0),
        # ratio_bp(sum, n*10000) is the signed mean, half away from zero.
        seasonal_mean_bp=ratio_bp(sum(seasonal), len(seasonal) * 10000) if seasonal else 0,
    )


def _variance_bp(actual: int, expected: int) -> int:
    return ratio_bp(actual - expected, expected) if expected else 0


def supplier_statement_report(store: Store, period: str) -> dict[str, object]:
    """Statements reconciled to payment lines, levies, and forecasts.

    Lines join through their run's period; totals sum statement rows.
    """
    period_bounds(period)
    runs = {str(r["code"]): r for r in store.all_records("milk_payment_run")}
    lines = [
        row
        for row in store.all_records("supplier_payment_line")
        if row["status"] != "void" and str(runs.get(str(row["run"]), {}).get("period")) == period
    ]
    levies = [
        row
        for row in store.all_records("transport_levy", filters={"period": period})
        if row["status"] in ("assessed", "applied")
    ]
    forecasts = grouped_by(
        store.all_records("payment_forecast", filters={"period": period, "status": "recorded"}),
        "supplier",
    )
    gross_by = sum_by(lines, "supplier", "gross_cents")
    net_by = sum_by(lines, "supplier", "net_cents")
    volume_by = sum_by(lines, "supplier", "volume_ml")
    levy_by = sum_by(levies, "supplier", "amount_cents")
    rows: list[dict[str, object]] = []
    forecast_cents = forecast_actual = 0
    for row in store.all_records("supplier_statement", filters={"period": period}):
        if row["status"] == "void":
            continue
        supplier = str(row["supplier"])
        net, volume = net_by.get(supplier, 0), volume_by.get(supplier, 0)
        rows.append(
            {
                "statement": row["code"],
                **pick(row, *_STATEMENT_ROW),
                "line_gross_cents": gross_by.get(supplier, 0),
                "gross_variance_cents": _int(row, "gross_cents") - gross_by.get(supplier, 0),
                "levy_total_cents": levy_by.get(supplier, 0),
                "levies_variance_cents": _int(row, "levies_cents") - levy_by.get(supplier, 0),
                "line_net_cents": net,
                "line_volume_ml": volume,
                "forecasts": [
                    {
                        **pick(item, "basis", "forecast_cents", "forecast_volume_ml"),
                        "actual_net_cents": net,
                        "variance_cents": net - _int(item, "forecast_cents"),
                        "variance_bp": _variance_bp(net, _int(item, "forecast_cents")),
                        "actual_volume_ml": volume,
                        "volume_variance_bp": _variance_bp(
                            volume, _int(item, "forecast_volume_ml")
                        ),
                    }
                    for item in forecasts.get(supplier, [])
                ],
            }
        )
        if forecasts.get(supplier):
            forecast_cents += sum(_int(item, "forecast_cents") for item in forecasts[supplier])
            forecast_actual += net
    rows.sort(key=lambda item: str(item["supplier"]))
    return period_report(
        period,
        statements=rows,
        statement_count=len(rows),
        **{field: sum(int(str(item[field])) for item in rows) for field in _TOTALS},
        forecast_cents=forecast_cents,
        forecast_variance_bp=_variance_bp(forecast_actual, forecast_cents),
    )


register("price_schedule", validate=_schedule_validate, before_transition=_schedule_transition)
register("transport_levy", validate=_levy_validate)
register("payment_forecast", validate=_forecast_validate)
register("supplier_statement", validate=_statement_validate)
register("contract_renewal", validate=_renewal_validate)
