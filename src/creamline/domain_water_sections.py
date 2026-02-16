"""Cell builders for water meter integrity reporting."""

from __future__ import annotations

from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import WEEKDAYS, date_of


def _reading_ml(row: Record) -> int:
    return int(row["reading_ml"] or 0)


def meter_cell(
    meter: str, readings: list[Record], start: date, end: date
) -> dict[str, object] | None:
    """One meter's period usage, interval cadence, and staleness."""
    ordered = sorted(readings, key=lambda row: str(row["read_on"]))
    in_period = [
        row
        for row in ordered
        if (read_on := date_of(row.get("read_on"))) is not None and start <= read_on <= end
    ]
    if not in_period:
        return None
    before = [
        row
        for row in ordered
        if (read_on := date_of(row.get("read_on"))) is not None and read_on < start
    ]
    opening = before[-1] if before else in_period[0]
    closing = in_period[-1]
    opening_on = date_of(opening.get("read_on")) or start
    closing_on = date_of(closing.get("read_on")) or end
    span_days = (closing_on - opening_on).days
    usage_ml = _reading_ml(closing) - _reading_ml(opening)
    sequence = [opening, *in_period] if before else in_period
    intervals = [
        {
            "from_on": str(previous["read_on"]),
            "to_on": str(current["read_on"]),
            "days": (
                (date_of(current.get("read_on")) or end)
                - (date_of(previous.get("read_on")) or start)
            ).days,
            "usage_ml": _reading_ml(current) - _reading_ml(previous),
            "estimated": bool(current["estimated"]),
        }
        for previous, current in pairwise(sequence)
    ]
    gaps = [int(str(interval["days"])) for interval in intervals]
    estimated = sum(1 for row in in_period if row["estimated"])
    largest = max(
        intervals,
        key=lambda interval: (int(str(interval["usage_ml"])), str(interval["to_on"])),
        default=None,
    )
    return {
        "meter": meter,
        "readings": len(in_period),
        "estimated_readings": estimated,
        "estimated_bp": ratio_bp_or_none(estimated, len(in_period)),
        "opening_on": str(opening["read_on"]),
        "opening_ml": _reading_ml(opening),
        "opening_is_first_reading": not before,
        "closing_on": str(closing["read_on"]),
        "closing_ml": _reading_ml(closing),
        "usage_ml": usage_ml,
        "span_days": span_days,
        "daily_usage_ml": usage_ml // span_days if span_days else None,
        "intervals": len(intervals),
        "interval_gap_days": distribution(gaps),
        "zero_use_intervals": sum(
            1 for interval in intervals if int(str(interval["usage_ml"])) == 0
        ),
        "largest_interval": largest,
        "interval_rows": intervals,
        "interval_daily_usage_ml": distribution(
            int(str(interval["usage_ml"])) // int(str(interval["days"]))
            for interval in intervals
            if int(str(interval["days"])) > 0
        ),
        "readings_by_weekday": count_by(
            in_period,
            lambda row: WEEKDAYS[(date_of(row.get("read_on")) or start).weekday()],
        ),
        "stale_days_at_period_end": (end - closing_on).days,
        "covers_period_end": closing_on == end,
    }


def balance_cell(balance: Record | None, meter_usage_ml: int) -> dict[str, object]:
    """Recorded water balance reconciled against metered usage."""
    if balance is None:
        return {
            "recorded": False,
            "intake_ml": None,
            "meter_usage_ml": meter_usage_ml,
            "intake_less_meter_ml": None,
            "meter_share_of_intake_bp": None,
        }
    intake_ml = int(balance["intake_ml"] or 0)
    parts = {
        field: int(balance[field] or 0)
        for field in ("process_ml", "cip_ml", "domestic_ml", "effluent_ml", "unaccounted_ml")
    }
    return {
        "recorded": True,
        "code": balance["code"],
        "intake_ml": intake_ml,
        **parts,
        "parts_total_ml": sum(parts.values()),
        "identity_holds": sum(parts.values()) == intake_ml,
        "unaccounted_bp": ratio_bp_or_none(parts["unaccounted_ml"], intake_ml),
        "meter_usage_ml": meter_usage_ml,
        "intake_less_meter_ml": intake_ml - meter_usage_ml,
        "meter_share_of_intake_bp": ratio_bp_or_none(meter_usage_ml, intake_ml),
        "effluent_share_bp": ratio_bp_or_none(parts["effluent_ml"], intake_ml),
        "part_shares_bp": {
            field: ratio_bp_or_none(value, intake_ml) for field, value in parts.items()
        },
    }


def reuse_cell(rows: list[Record]) -> dict[str, object]:
    """Rinse-water recovery beside metered intake, never netted."""
    recovered = sum(int(row["recovered_ml"] or 0) for row in rows)
    reused = sum(int(row["reused_ml"] or 0) for row in rows)
    discharged = sum(int(row["discharged_ml"] or 0) for row in rows)
    return {
        "records": len(rows),
        "recovered_ml": recovered,
        "reused_ml": reused,
        "discharged_ml": discharged,
        "unaccounted_ml": recovered - reused - discharged,
        "reuse_bp": ratio_bp_or_none(reused, recovered),
        "turbidity_ntu": distribution(int(row["turbidity_ntu"] or 0) for row in rows),
        "by_status": {
            status: sum(1 for row in rows if row["status"] == status)
            for status in sorted({str(row["status"]) for row in rows})
        },
        "by_equipment": {
            equipment: {
                "records": len(group),
                "recovered_ml": sum(int(row["recovered_ml"] or 0) for row in group),
                "reused_ml": sum(int(row["reused_ml"] or 0) for row in group),
                "reuse_bp": ratio_bp_or_none(
                    sum(int(row["reused_ml"] or 0) for row in group),
                    sum(int(row["recovered_ml"] or 0) for row in group),
                ),
            }
            for equipment, group in sorted(grouped_by(rows, "equipment").items())
        },
    }


def discharge_cell(rows: list[Record], balance: Record | None) -> dict[str, object]:
    """Effluent discharge volume against the balance effluent figure."""
    volume_ml = sum(int(row["volume_ml"] or 0) for row in rows)
    balance_effluent = int(balance["effluent_ml"] or 0) if balance else None
    return {
        "discharge_days": len(rows),
        "volume_ml": volume_ml,
        "daily_volume_ml": distribution(int(row["volume_ml"] or 0) for row in rows),
        "balance_effluent_ml": balance_effluent,
        "discharge_less_balance_ml": (
            volume_ml - balance_effluent if balance_effluent is not None else None
        ),
        "discharge_share_of_balance_bp": (
            ratio_bp_or_none(volume_ml, balance_effluent) if balance_effluent is not None else None
        ),
        "by_weekday": count_by(
            rows,
            lambda row: WEEKDAYS[(date_of(row.get("discharged_on")) or date(2000, 1, 3)).weekday()],
        ),
    }
