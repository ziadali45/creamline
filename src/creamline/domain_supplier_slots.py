"""Slot cells for supplier integrity."""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_supplier_coverage import load_coverage, supplier_day
from creamline.domain_suppliers import paid_loads
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import WEEKDAYS, int_field, minutes_of_day


def slot_cells(
    slots: list[Record], loads: list[Record], start: date, end: date
) -> dict[str, object]:
    """Weekly delivery slots against accepted load weekdays."""
    active = [row for row in slots if row["status"] == "active"]
    accepted = paid_loads(loads)
    occurrences = {name: 0 for name in WEEKDAYS}
    cursor = start
    while cursor <= end:
        occurrences[WEEKDAYS[cursor.weekday()]] += 1
        cursor += timedelta(days=1)
    capacity: dict[tuple[str, str], int] = {}
    for row in active:
        key = (str(row["supplier"]), str(row["weekday"]))
        capacity[key] = capacity.get(key, 0) + int_field(row, "capacity_ml")
    expected_ml = sum(
        amount * occurrences[weekday] for (_supplier, weekday), amount in capacity.items()
    )
    day_volume: dict[tuple[str, str], int] = {}
    for row in accepted:
        key = (str(row["supplier"]), str(row["received_on"]))
        day_volume[key] = day_volume.get(key, 0) + int_field(row, "volume_ml")
    over_days: list[str] = []
    excess_ml = 0
    for (supplier, received), volume_ml in sorted(day_volume.items()):
        weekday = WEEKDAYS[date.fromisoformat(received).weekday()]
        day_capacity = capacity.get((supplier, weekday), 0)
        if day_capacity and volume_ml > day_capacity:
            over_days.append(f"{supplier}@{received}")
            excess_ml += volume_ml - day_capacity
    active_by_supplier = grouped_by(active, "supplier")
    accepted_by_supplier = grouped_by(accepted, "supplier")
    supplier_rows: dict[str, object] = {}
    for supplier in sorted(set(active_by_supplier) | set(accepted_by_supplier)):
        own_slots = active_by_supplier.get(supplier, [])
        own_accepted = accepted_by_supplier.get(supplier, [])
        covered = [
            row
            for row in own_accepted
            if (supplier, WEEKDAYS[supplier_day(row, "received_on").weekday()]) in capacity
        ]
        supplier_rows[supplier] = {
            "active_slots": len(own_slots),
            "weekdays": sorted({str(row["weekday"]) for row in own_slots}),
            "weekly_capacity_ml": total_of(own_slots, "capacity_ml"),
            "weekly_window_minutes": sum(
                minutes_of_day(row["window_end"], "window_end")
                - minutes_of_day(row["window_start"], "window_start")
                for row in own_slots
            ),
            "expected_capacity_ml": sum(
                int_field(row, "capacity_ml") * occurrences[str(row["weekday"])]
                for row in own_slots
            ),
            "accepted_loads": len(own_accepted),
            "accepted_volume_ml": total_of(own_accepted, "volume_ml"),
            "covered_volume_ml": total_of(covered, "volume_ml"),
            "uncovered_load_codes": sorted(
                str(row["code"]) for row in own_accepted if row not in covered
            ),
        }
    slot_rows: dict[str, object] = {}
    for row in sorted(active, key=lambda item: str(item["code"])):
        slot_rows[str(row["code"])] = {
            "supplier": str(row["supplier"]),
            "weekday": str(row["weekday"]),
            "window": f"{row['window_start']}-{row['window_end']}",
            "window_minutes": minutes_of_day(row["window_end"], "window_end")
            - minutes_of_day(row["window_start"], "window_start"),
            "capacity_ml": int_field(row, "capacity_ml"),
            "occurrences_in_period": occurrences[str(row["weekday"])],
            "expected_capacity_ml": int_field(row, "capacity_ml")
            * occurrences[str(row["weekday"])],
        }
    coverage = load_coverage(
        accepted,
        lambda row: (
            (str(row["supplier"]), WEEKDAYS[supplier_day(row, "received_on").weekday()]) in capacity
        ),
    )
    return {
        "slots": len(slots),
        "slots_by_status": count_by(slots, "status"),
        "active_slots": len(active),
        "weekday_occurrences": occurrences,
        "weekly_capacity_ml": total_of(active, "capacity_ml"),
        "expected_capacity_ml": expected_ml,
        "covered_capacity_use_bp": ratio_bp_or_none(
            int(str(coverage["covered_volume_ml"])), expected_ml
        ),
        "over_capacity_supplier_days": over_days,
        "over_capacity_excess_ml": excess_ml,
        "capacity_ml": distribution(int_field(row, "capacity_ml") for row in active),
        "by_supplier": supplier_rows,
        "by_slot": slot_rows,
        **coverage,
    }
