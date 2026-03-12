"""Water meter integrity: cadence, estimation, and reconciliation.

Water usage states opening-to-closing usage per meter. It does
not state whether the readings behind that usage can be trusted:
how often each meter was read, how much of the period rests on
estimated readings, whether a meter went stale before period
end, or whether metered usage reconciles with the recorded
water balance intake. This report derives those integrity
figures from the reading sequence itself. Intervals run from
the opening reading (the last before the period, or the first
inside it when none exists) through each in-period reading.

Metered usage, balance intake, rinse-water recovery, and
effluent discharge are stated beside each other and reconciled
by difference and share, never netted into one figure: reuse
is internal recirculation, and discharge is an outflow the
balance already counts. No meter register maximum, rollover
count, reader identity, or sub-daily reading time is recorded:
those figures are ``None`` with basis.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_water_sections import (
    balance_cell,
    concentration_cell,
    discharge_cell,
    interval_extremes_cell,
    meter_cell,
    reuse_cell,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import distribution, grouped_by, in_period, ratio_bp_or_none
from creamline.units import period_bounds, previous_period

_WATER_INTEGRITY_BASIS = {
    "meters": "recorded readings per meter; opening is the last reading "
    "before the period or the first inside it, closing the last inside",
    "intervals": "consecutive reading pairs from opening through closing; "
    "gap days and usage per interval, largest interval named",
    "estimated": "readings flagged estimated over in-period readings; "
    "estimated usage is not separated from measured usage",
    "staleness": "period end less the closing reading date; a meter "
    "whose closing reading predates period end does not cover it",
    "reconciliation": "metered usage against water_balance intake for "
    "the same period by difference and share; parts identity checked",
    "reuse_discharge": "rinse recovery and effluent discharge beside "
    "intake, never netted; discharge against balance effluent",
    "previous": "the same metered usage and reading derivations over "
    "the previous period; deltas current less previous",
}

_WATER_INTEGRITY_GAPS = {
    "meter_register_maximum_ml": None,
    "rollover_count": None,
    "reader_identity": None,
    "reading_time_of_day": None,
    "estimated_usage_ml": None,
}


def _meter_cells(readings: list[Record], period: str) -> list[dict[str, object]]:
    start, end = period_bounds(period)
    recorded = [row for row in readings if row["status"] == "recorded"]
    return [
        cell
        for meter, group in sorted(grouped_by(recorded, "meter").items())
        if (cell := meter_cell(meter, group, start, end)) is not None
    ]


def _headline(readings: list[Record], period: str) -> dict[str, object]:
    cells = _meter_cells(readings, period)
    return {
        "meters": len(cells),
        "readings": sum(int(str(cell["readings"])) for cell in cells),
        "estimated_readings": sum(int(str(cell["estimated_readings"])) for cell in cells),
        "usage_ml": sum(int(str(cell["usage_ml"])) for cell in cells),
    }


def water_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Meter cadence, estimation, staleness, and balance reconciliation."""
    start, end = period_bounds(period)
    readings = store.all_records("water_meter_reading")
    balances = store.all_records("water_balance")
    reuse_rows = store.all_records("rinse_water_reuse")
    discharges = store.all_records("effluent_discharge")
    cells = _meter_cells(readings, period)
    usage_ml = sum(int(str(cell["usage_ml"])) for cell in cells)
    reading_count = sum(int(str(cell["readings"])) for cell in cells)
    estimated_count = sum(int(str(cell["estimated_readings"])) for cell in cells)
    balance = next(
        (row for row in balances if row["status"] == "recorded" and str(row["period"]) == period),
        None,
    )
    period_reuse = [
        row for row in in_period(reuse_rows, "recorded_on", period) if row["status"] != "void"
    ]
    period_discharge = [
        row for row in in_period(discharges, "discharged_on", period) if row["status"] == "recorded"
    ]
    headline = _headline(readings, period)
    previous = _headline(readings, previous_period(period))
    previous_balance = next(
        (
            row
            for row in balances
            if row["status"] == "recorded" and str(row["period"]) == previous_period(period)
        ),
        None,
    )
    period_readings = [
        row for row in in_period(readings, "read_on", period) if row["status"] == "recorded"
    ]
    week_buckets: dict[str, dict[str, int]] = {}
    for row in period_readings:
        read_day = int(str(row["read_on"])[8:10])
        bucket_start = min((read_day - 1) // 7 * 7 + 1, 22)
        bucket_end = (end - start).days + 1 if bucket_start == 22 else bucket_start + 6
        bucket = f"days_{bucket_start}_{bucket_end}"
        cell = week_buckets.setdefault(bucket, {"readings": 0, "estimated": 0})
        cell["readings"] += 1
        cell["estimated"] += 1 if row["estimated"] else 0
    integrity_sections: dict[str, object] = {
        "meters": cells,
        "integrity": {
            "meters": len(cells),
            "readings": reading_count,
            "estimated_readings": estimated_count,
            "estimated_bp": ratio_bp_or_none(estimated_count, reading_count),
            "usage_ml": usage_ml,
            "daily_usage_ml": distribution(
                int(str(cell["daily_usage_ml"]))
                for cell in cells
                if cell["daily_usage_ml"] is not None
            ),
            "meters_without_opening": sorted(
                str(cell["meter"]) for cell in cells if cell["opening_is_first_reading"]
            ),
            "meters_not_covering_period_end": sorted(
                str(cell["meter"]) for cell in cells if not cell["covers_period_end"]
            ),
            "stale_days_at_period_end": distribution(
                int(str(cell["stale_days_at_period_end"])) for cell in cells
            ),
            "zero_use_intervals": sum(int(str(cell["zero_use_intervals"])) for cell in cells),
            "void_readings_in_period": len(
                [row for row in in_period(readings, "read_on", period) if row["status"] == "void"]
            ),
            "period_days": (end - start).days + 1,
        },
        "concentration": concentration_cell(cells),
        "interval_extremes": interval_extremes_cell(cells),
        "reading_coverage": {
            "by_week_bucket": dict(sorted(week_buckets.items())),
            "meters_read_in_final_week": sorted(
                {
                    str(row["meter"])
                    for row in period_readings
                    if int(str(row["read_on"])[8:10]) > (end - start).days + 1 - 7
                }
            ),
        },
        "reconciliation": balance_cell(balance, usage_ml),
        "reuse": reuse_cell(period_reuse),
        "discharge": discharge_cell(period_discharge, balance),
        "previous": {
            "period": previous_period(period),
            **previous,
            "usage_delta_ml": int(str(headline["usage_ml"])) - int(str(previous["usage_ml"])),
            "readings_delta": int(str(headline["readings"])) - int(str(previous["readings"])),
            "balance_recorded": previous_balance is not None,
            "balance_intake_ml": (
                int(previous_balance["intake_ml"] or 0) if previous_balance else None
            ),
            "balance_unaccounted_ml": (
                int(previous_balance["unaccounted_ml"] or 0) if previous_balance else None
            ),
            "intake_delta_ml": (
                int(balance["intake_ml"] or 0) - int(previous_balance["intake_ml"] or 0)
                if balance and previous_balance
                else None
            ),
        },
    }
    return analytics_report(
        period, _WATER_INTEGRITY_BASIS, integrity_sections, gaps=dict(_WATER_INTEGRITY_GAPS)
    )
