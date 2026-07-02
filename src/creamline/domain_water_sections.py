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
    water_parts = {
        field: int(balance[field] or 0)
        for field in ("process_ml", "cip_ml", "domestic_ml", "effluent_ml", "unaccounted_ml")
    }
    return {
        "recorded": True,
        "code": balance["code"],
        "intake_ml": intake_ml,
        **water_parts,
        "parts_total_ml": sum(water_parts.values()),
        "identity_holds": sum(water_parts.values()) == intake_ml,
        "unaccounted_bp": ratio_bp_or_none(water_parts["unaccounted_ml"], intake_ml),
        "meter_usage_ml": meter_usage_ml,
        "intake_less_meter_ml": intake_ml - meter_usage_ml,
        "meter_share_of_intake_bp": ratio_bp_or_none(meter_usage_ml, intake_ml),
        "effluent_share_bp": ratio_bp_or_none(water_parts["effluent_ml"], intake_ml),
        "part_shares_bp": {
            field: ratio_bp_or_none(value, intake_ml) for field, value in water_parts.items()
        },
    }


def reuse_cell(water_rows: list[Record]) -> dict[str, object]:
    """Rinse-water recovery beside metered intake, never netted."""
    recovered = sum(int(row["recovered_ml"] or 0) for row in water_rows)
    reused = sum(int(row["reused_ml"] or 0) for row in water_rows)
    discharged = sum(int(row["discharged_ml"] or 0) for row in water_rows)
    return {
        "records": len(water_rows),
        "recovered_ml": recovered,
        "reused_ml": reused,
        "discharged_ml": discharged,
        "unaccounted_ml": recovered - reused - discharged,
        "reuse_bp": ratio_bp_or_none(reused, recovered),
        "turbidity_ntu": distribution(int(row["turbidity_ntu"] or 0) for row in water_rows),
        "by_status": {
            status: sum(1 for row in water_rows if row["status"] == status)
            for status in sorted({str(row["status"]) for row in water_rows})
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
            for equipment, group in sorted(grouped_by(water_rows, "equipment").items())
        },
    }


def discharge_cell(water_rows: list[Record], balance: Record | None) -> dict[str, object]:
    """Effluent discharge volume against the balance effluent figure."""
    volume_ml = sum(int(row["volume_ml"] or 0) for row in water_rows)
    balance_effluent = int(balance["effluent_ml"] or 0) if balance else None
    return {
        "discharge_days": len(water_rows),
        "volume_ml": volume_ml,
        "daily_volume_ml": distribution(int(row["volume_ml"] or 0) for row in water_rows),
        "balance_effluent_ml": balance_effluent,
        "discharge_less_balance_ml": (
            volume_ml - balance_effluent if balance_effluent is not None else None
        ),
        "discharge_share_of_balance_bp": (
            ratio_bp_or_none(volume_ml, balance_effluent) if balance_effluent is not None else None
        ),
        "by_weekday": count_by(
            water_rows,
            lambda row: WEEKDAYS[(date_of(row.get("discharged_on")) or date(2000, 1, 3)).weekday()],
        ),
        "bod_load_grams": sum(
            int(row["volume_ml"] or 0) * int(row["bod_mg_per_litre"] or 0) // 1_000_000
            for row in water_rows
        ),
        "cod_load_grams": sum(
            int(row["volume_ml"] or 0) * int(row["cod_mg_per_litre"] or 0) // 1_000_000
            for row in water_rows
        ),
        "solids_load_grams": sum(
            int(row["volume_ml"] or 0) * int(row["suspended_solids_mg_per_litre"] or 0) // 1_000_000
            for row in water_rows
        ),
        "peak_bod_mg_per_litre": max(
            (int(row["bod_mg_per_litre"] or 0) for row in water_rows), default=0
        ),
    }


def concentration_cell(cells: list[dict[str, object]]) -> dict[str, object]:
    """Metered usage concentration across meters."""
    usages = {str(cell["meter"]): int(str(cell["usage_ml"])) for cell in cells}
    total = sum(usages.values())
    ranked = sorted(usages.items(), key=lambda item: (-item[1], item[0]))
    return {
        "usage_ml_by_meter": dict(sorted(usages.items())),
        "usage_shares_bp": {
            meter: ratio_bp_or_none(usage, total) for meter, usage in sorted(usages.items())
        },
        "largest_meter": (
            {
                "meter": ranked[0][0],
                "usage_ml": ranked[0][1],
                "share_bp": ratio_bp_or_none(ranked[0][1], total),
            }
            if ranked
            else None
        ),
        "top_two_share_bp": ratio_bp_or_none(sum(usage for _meter, usage in ranked[:2]), total),
        "usage_distribution_ml": distribution(usages.values()),
    }


def interval_extremes_cell(cells: list[dict[str, object]]) -> dict[str, object]:
    """Fastest, slowest, and longest reading intervals across meters."""
    intervals: list[dict[str, object]] = []
    for cell in cells:
        water_rows = cell["interval_rows"]
        if not isinstance(water_rows, list):
            continue
        for row in water_rows:
            if not isinstance(row, dict):
                continue
            days = int(str(row["days"]))
            intervals.append(
                {
                    "meter": cell["meter"],
                    **row,
                    "daily_usage_ml": int(str(row["usage_ml"])) // days if days else None,
                }
            )
    rated = [row for row in intervals if row["daily_usage_ml"] is not None]
    fastest = max(
        rated,
        key=lambda row: (int(str(row["daily_usage_ml"])), str(row["to_on"])),
        default=None,
    )
    slowest = min(
        rated,
        key=lambda row: (int(str(row["daily_usage_ml"])), str(row["to_on"])),
        default=None,
    )
    longest_gap = max(
        intervals,
        key=lambda row: (int(str(row["days"])), str(row["to_on"])),
        default=None,
    )
    return {
        "intervals": len(intervals),
        "gap_days": distribution(int(str(row["days"])) for row in intervals),
        "estimated_intervals": sum(1 for row in intervals if row["estimated"]),
        "fastest_interval": fastest,
        "slowest_interval": slowest,
        "longest_gap_interval": longest_gap,
    }
