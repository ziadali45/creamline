"""Supplier statement reconciliation report.

Split from supplier pricing rules at the reporting seam: the rules
module owns schedule/levy/forecast/statement validation; this module
only reads statements, payment lines, levies, and forecasts to
reconcile them per supplier for one period.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import grouped_by, period_report, pick, sum_by
from creamline.units import int_field, period_bounds, ratio_bp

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


def _variance_bp(actual: int, expected: int) -> int:
    return ratio_bp(actual - expected, expected) if expected else 0


def _forecast_row(item: Record, net: int, volume: int) -> dict[str, object]:
    forecast_cents = int_field(item, "forecast_cents")
    forecast_volume = int_field(item, "forecast_volume_ml")
    return {
        **pick(item, "basis", "forecast_cents", "forecast_volume_ml"),
        "actual_net_cents": net,
        "variance_cents": net - forecast_cents,
        "variance_bp": _variance_bp(net, forecast_cents),
        "actual_volume_ml": volume,
        "volume_variance_bp": _variance_bp(volume, forecast_volume),
    }


def _statement_row(
    row: Record,
    gross_by: dict[str, int],
    levy_by: dict[str, int],
    net_by: dict[str, int],
    volume_by: dict[str, int],
    forecasts: dict[str, list[Record]],
) -> dict[str, object]:
    supplier = str(row["supplier"])
    net, volume = net_by.get(supplier, 0), volume_by.get(supplier, 0)
    return {
        "statement": row["code"],
        **pick(row, *_STATEMENT_ROW),
        "line_gross_cents": gross_by.get(supplier, 0),
        "gross_variance_cents": int_field(row, "gross_cents") - gross_by.get(supplier, 0),
        "levy_total_cents": levy_by.get(supplier, 0),
        "levies_variance_cents": int_field(row, "levies_cents") - levy_by.get(supplier, 0),
        "line_net_cents": net,
        "line_volume_ml": volume,
        "forecasts": [_forecast_row(item, net, volume) for item in forecasts.get(supplier, [])],
    }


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
    statements = [
        row
        for row in store.all_records("supplier_statement", filters={"period": period})
        if row["status"] != "void"
    ]
    joined = (
        _statement_row(row, gross_by, levy_by, net_by, volume_by, forecasts) for row in statements
    )
    rows = sorted(joined, key=lambda item: str(item["supplier"]))
    forecast_cents = sum(
        int_field(item, "forecast_cents")
        for row in statements
        for item in forecasts.get(str(row["supplier"]), [])
    )
    forecast_actual = sum(
        net_by.get(str(row["supplier"]), 0)
        for row in statements
        if forecasts.get(str(row["supplier"]))
    )
    supplier_statement_report_figures: dict[str, object] = {
        "statements": rows,
        "statement_count": len(rows),
        **{field: sum(int(str(item[field])) for item in rows) for field in _TOTALS},
        "forecast_cents": forecast_cents,
        "forecast_variance_bp": _variance_bp(forecast_actual, forecast_cents),
    }
    return period_report(period, **supplier_statement_report_figures)
