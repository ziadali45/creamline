"""Standing-order period analytics: expected weeks against generation.

The standing-due listing answers one date; this is the period cohort behind
it. Expected occurrences are the weekday dates in the period inside each
active order's window — status is read as it stands now, because no pause
history is recorded, so paused and cancelled orders sit beside with the
occurrences their window would have produced. A generated order carries the
exact generation note; it matches an occurrence when its ordered date is
that weekday date, and its lines are compared with the standing line for
drift. Scans are batched and grouped in memory; no per-row store calls.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_standing_orders import GENERATED_NOTE, occurrence_dates
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    cells_of,
    code_list,
    count_where,
    distribution,
    grouped_by,
    line_totals,
    line_value_cents,
    ratio_bp_or_none,
    repeat_names,
    sorted_counts,
    top_of,
)
from creamline.units import (
    date_of,
    delta_bp,
    delta_or_none,
    int_field,
    period_bounds,
    previous_period,
)

_STANDING_ORDER_BASIS = {
    "expected": "weekday dates in period inside the window, active as they stand",
    "generated": "sales orders carrying the exact generation note, ordered in period",
    "matched": "generated ordered_on equals an expected date, not cancelled",
    "beside": "paused/cancelled would-be occurrences, cancelled generated orders",
    "drift": "generated lines against the standing product, units and price",
    "gaps": "pause history, skip reasons and amendments unrecorded"}  # fmt: skip
_STANDING_ORDER_GAPS = dict.fromkeys(
    ("pause_history", "skip_reason", "amendment_history", "price_list_ref", "delivery_slot")
)


def _standing_code(order: Record) -> str | None:
    notes = str(order.get("notes") or "")
    return notes[len(GENERATED_NOTE) :] if notes.startswith(GENERATED_NOTE) else None


def _expected_map(rows: list[Record], start: date, end: date) -> dict[str, list[date]]:
    return {str(row["code"]): occurrence_dates(row, start, end) for row in rows}


def _generated_in(orders: list[Record], period: str) -> list[Record]:
    return [
        order
        for order in orders
        if _standing_code(order) and str(order["ordered_on"]).startswith(period)
    ]


def _match(
    expected: dict[str, list[date]], generated: list[Record]
) -> tuple[dict[str, list[Record]], list[Record], list[Record]]:
    """Split generated orders into matched, off-schedule, cancelled."""
    matched: dict[str, list[Record]] = {}
    off_schedule, cancelled = [], []
    seen: set[tuple[str, str]] = set()
    for order in generated:
        code = str(_standing_code(order))
        if order["status"] == "cancelled":
            cancelled.append(order)
            continue
        key = (code, str(order["ordered_on"]))
        if date_of(order["ordered_on"]) in expected.get(code, []) and key not in seen:
            matched.setdefault(code, []).append(order)
            seen.add(key)
        else:
            off_schedule.append(order)
    return matched, off_schedule, cancelled


def _figures(
    active: list[Record],
    expected: dict[str, list[date]],
    matched: dict[str, list[Record]],
    totals: dict[str, int],
) -> dict[str, int | None]:
    codes = [str(row["code"]) for row in active]
    occurrences = sum(len(expected[code]) for code in codes)
    generated = sum(len(matched.get(code, [])) for code in codes)
    expected_value = sum(len(expected[code]) * line_value_cents(row)
                         for code, row in zip(codes, active, strict=True))  # fmt: skip
    generated_value = sum(totals.get(str(order["code"]), 0)
                          for code in codes for order in matched.get(code, []))  # fmt: skip
    return {
        "expected_occurrences": occurrences, "matched_generated": generated,
        "missed_occurrences": occurrences - generated,
        "occurrence_cover_bp": ratio_bp_or_none(generated, occurrences),
        "expected_value_cents": expected_value, "generated_value_cents": generated_value,
        "value_cover_bp": ratio_bp_or_none(generated_value, expected_value)}  # fmt: skip


def _cells(
    active: list[Record],
    expected: dict[str, list[date]],
    matched: dict[str, list[Record]],
    totals: dict[str, int],
    field: str,
) -> dict[str, dict[str, object]]:
    keys = ("expected_occurrences", "matched_generated", "missed_occurrences",
            "occurrence_cover_bp", "expected_value_cents", "generated_value_cents")  # fmt: skip

    def cell(rows: list[Record]) -> dict[str, object]:
        figures = _figures(rows, expected, matched, totals)
        return {"standing_orders": len(rows), **{key: figures[key] for key in keys}}

    return cells_of(grouped_by(active, field), cell)


def _missed(
    active: list[Record],
    expected: dict[str, list[date]],
    matched: dict[str, list[Record]],
) -> dict[str, object]:
    missed: list[str] = []
    fully_missed, fully_covered = [], []
    for row in active:
        code = str(row["code"])
        done = {str(order["ordered_on"]) for order in matched.get(code, [])}
        absent = [day for day in expected[code] if day.isoformat() not in done]
        missed.extend(f"{code}@{day.isoformat()}" for day in absent)
        if expected[code] and len(absent) == len(expected[code]):
            fully_missed.append(code)
        if expected[code] and not absent:
            fully_covered.append(code)
    return {
        "missed": sorted(missed),
        "fully_missed_orders": sorted(fully_missed),
        "fully_covered_orders": sorted(fully_covered),
        "orders_without_occurrence": sorted(
            str(row["code"]) for row in active if not expected[str(row["code"])]
        ),
    }


def _drift(
    standing: dict[str, Record],
    generated: list[Record],
    lines_by_order: dict[str, list[Record]],
) -> dict[str, object]:
    product, units, price, lineless, multi = [], [], [], [], []
    for order in generated:
        code = str(_standing_code(order))
        order_code = str(order["code"])
        lines = lines_by_order.get(order_code, [])
        if not lines:
            lineless.append(order_code)
        if len(lines) > 1:
            multi.append(order_code)
        row = standing.get(code)
        if row is None:
            continue
        for line in lines:
            if str(line["product_name"]) != str(row["product_name"]):
                product.append(order_code)
            if int_field(line, "units") != int_field(row, "units"):
                units.append(order_code)
            if int_field(line, "unit_price_cents") != int_field(row, "unit_price_cents"):
                price.append(order_code)  # fmt: skip
    return {
        "product_drift_orders": sorted(set(product)),
        "units_drift_orders": sorted(set(units)),
        "price_drift_orders": sorted(set(price)),
        "generated_without_lines": sorted(lineless),
        "generated_with_extra_lines": sorted(multi),
        "unknown_standing_orders": sorted(
            {str(_standing_code(o)) for o in generated if str(_standing_code(o)) not in standing}
        ),
    }


def _dated_codes(rows: list[Record], field: str, low: date, high: date) -> list[str]:
    dated = [r for r in rows if r[field] and low <= (date_of(r[field]) or low) <= high]
    return sorted(code_list(dated))


def _window(rows: list[Record], start: date, end: date) -> dict[str, object]:
    active = [row for row in rows if row["status"] == "active"]
    beside = [row for row in rows if row["status"] != "active"]
    soon = end + timedelta(days=30)
    would_be = {str(r["code"]): occurrence_dates(r, start, end) for r in beside}
    duplicates: dict[str, int] = {}
    for row in active:
        key = f"{row['customer']}|{row['product_name']}|{row['weekday']}"
        duplicates[key] = duplicates.get(key, 0) + 1
    return {
        "active_orders": len(active),
        "paused_orders": count_where(rows, "status", "paused"),
        "cancelled_orders": count_where(rows, "status", "cancelled"),
        "beside_would_be_occurrences": sum(len(d) for d in would_be.values()),
        "beside_would_be_value_cents": sum(
            len(would_be[str(row["code"])]) * line_value_cents(row) for row in beside
        ),
        "starting_in_period": _dated_codes(active, "starts_on", start, end),
        "ending_in_period": _dated_codes(active, "ends_on", start, end),
        "ending_within_30d_after_period": _dated_codes(
            active, "ends_on", end + timedelta(days=1), soon
        ),
        "open_ended_active": count_where(active, "ends_on", None),
        "duplicate_customer_product_weekday": repeat_names(duplicates),
    }


def standing_order_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Expected standing-order weeks against generated orders, one period."""
    start, end = period_bounds(period)
    rows = store.all_records("standing_order")
    orders = store.all_records("sales_order")
    lines = store.all_records("order_line")
    active = [row for row in rows if row["status"] == "active"]
    standing = {str(row["code"]): row for row in rows}
    totals = line_totals(lines, "order")
    expected = {str(r["code"]): occurrence_dates(r, start, end) for r in active}
    generated = _generated_in(orders, period)
    matched, off_schedule, cancelled = _match(expected, generated)
    headline = _figures(active, expected, matched, totals)
    prior_start, prior_end = period_bounds(previous_period(period))
    prior_expected = {str(r["code"]): occurrence_dates(r, prior_start, prior_end) for r in active}
    prior_matched, _, _ = _match(prior_expected, _generated_in(orders, previous_period(period)))
    prior = _figures(active, prior_expected, prior_matched, totals)
    customer_cells = _cells(active, expected, matched, totals, "customer")
    customer_value = {
        name: int(str(cell["expected_value_cents"])) for name, cell in customer_cells.items()
    }
    standing_order_sections: dict[str, object] = {
        "headline": {
            **headline,
            "generated_orders": len(generated),
            "off_schedule_generated": code_list(off_schedule),
            "cancelled_generated": code_list(cancelled),
            "generated_by_status": sorted_counts(generated, "status"),
            "generated_with_due_date": sum(1 for o in generated if o.get("due_on")),
            "manual_orders_in_period": sum(
                1
                for order in orders
                if not _standing_code(order) and str(order["ordered_on"]).startswith(period)
            ),
            "generators": sorted_counts(generated, "created_by"),
            "occurrences_per_order": distribution(len(dates) for dates in expected.values()),
            "weekly_value_cents": sum(line_value_cents(row) for row in active),
            "top_customer_expected_value": top_of(
                customer_value, int(str(headline["expected_value_cents"])), "expected_value_cents"
            ),
        },
        "by_weekday": _cells(active, expected, matched, totals, "weekday"),
        "by_customer": customer_cells,
        "by_product": _cells(active, expected, matched, totals, "product_name"),
        "missed": _missed(active, expected, matched),
        "drift": _drift(standing, generated, grouped_by(lines, "order")),
        "window": _window(rows, start, end),
        "previous_period": {
            "period": previous_period(period),
            **{
                key: prior[key]
                for key in (
                    "expected_occurrences",
                    "matched_generated",
                    "occurrence_cover_bp",
                    "expected_value_cents",
                    "generated_value_cents",
                )
            },
            "expected_delta_bp": delta_bp(
                int(str(headline["expected_occurrences"])),
                int(str(prior["expected_occurrences"])),
            ),
            "generated_delta_bp": delta_bp(
                int(str(headline["matched_generated"])),
                int(str(prior["matched_generated"])),
            ),
            "cover_delta_bp": delta_or_none(
                headline["occurrence_cover_bp"], prior["occurrence_cover_bp"]
            ),
        },
    }
    return analytics_report(
        period, _STANDING_ORDER_BASIS, standing_order_sections, gaps=dict(_STANDING_ORDER_GAPS)
    )
