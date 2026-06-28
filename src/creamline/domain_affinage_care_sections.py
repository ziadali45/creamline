"""Weighing, reservation, movement, and cave cells for affinage integrity."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_affinage_sections import affinage_day
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import int_field

TEMP_BAND_MDEG = 1000
HUMIDITY_BAND_BP = 500


def weighing_cells(
    weighings: list[Record], wheels: list[Record], start: date, end: date
) -> dict[str, object]:
    recorded = [row for row in weighings if row["status"] == "recorded"]
    period_rows = [row for row in recorded if start <= affinage_day(row, "weighed_on") <= end]
    history = grouped_by(
        [row for row in recorded if affinage_day(row, "weighed_on") <= end], "wheel"
    )
    live = [row for row in wheels if row["status"] in ("aging", "ready")]
    by_wheel: dict[str, object] = {}
    stale: list[str] = []
    disagreements: list[str] = []
    for wheel in sorted(live, key=lambda row: str(row["code"])):
        code = str(wheel["code"])
        rows = sorted(
            history.get(code, []), key=lambda row: (str(row["weighed_on"]), str(row["code"]))
        )
        period_own = [row for row in rows if start <= affinage_day(row, "weighed_on") <= end]
        latest = rows[-1] if rows else None
        current = int_field(wheel, "current_weight_grams") or int_field(wheel, "weight_grams")
        if latest is None or affinage_day(latest, "weighed_on") < start:
            stale.append(code)
        if latest is not None and int_field(latest, "weight_grams") != current:
            disagreements.append(code)
        by_wheel[code] = {
            "weighings_in_period": len(period_own), "weighings_to_period_end": len(rows),
            "first_period_grams": (int_field(period_own[0], "weight_grams")
                                   if period_own else None),
            "latest_period_grams": (int_field(period_own[-1], "weight_grams")
                                    if period_own else None),
            "period_change_grams": (int_field(period_own[-1], "weight_grams")
                                    - int_field(period_own[0], "weight_grams")
                                    if len(period_own) >= 2 else None),
            "latest_on": str(latest["weighed_on"]) if latest is not None else None,
            "latest_grams": int_field(latest, "weight_grams") if latest is not None else None,
            "current_grams": current,
            "loss_from_moulding_bp": ((int_field(wheel, "weight_grams") - current) * 10_000
                                      // int_field(wheel, "weight_grams")),
            "scales": sorted({str(row["scale"]) for row in period_own if row.get("scale")}),
        }  # fmt: skip
    return {
        "weighings": len(period_rows),
        "wheels_weighed": len({str(row["wheel"]) for row in period_rows}),
        "weight_grams": distribution(int_field(row, "weight_grams") for row in period_rows),
        "scales": sorted({str(row["scale"]) for row in period_rows if row.get("scale")}),
        "stale_wheels": sorted(stale), "current_weight_disagreements": sorted(disagreements),
        "by_wheel": by_wheel,
    }  # fmt: skip


def reservation_cells(
    reservations: list[Record],
    movements: list[Record],
    wheels: list[Record],
    start: date,
    end: date,
) -> dict[str, object]:
    period_reservations = [
        row for row in reservations if start <= affinage_day(row, "reserved_on") <= end
    ]
    held = [
        row
        for row in reservations
        if row["status"] == "held" and affinage_day(row, "reserved_on") <= end
    ]
    period_movements = [
        row
        for row in movements
        if row["status"] == "recorded" and start <= affinage_day(row, "moved_on") <= end
    ]
    movement_history = grouped_by(
        [
            row
            for row in movements
            if row["status"] == "recorded" and affinage_day(row, "moved_on") <= end
        ],
        "wheel",
    )
    disagreements: list[str] = []
    for wheel in wheels:
        rows = sorted(
            movement_history.get(str(wheel["code"]), []),
            key=lambda row: (str(row["moved_on"]), str(row["code"])),
        )
        if rows and str(rows[-1]["to_room"]) != str(wheel["room"]):
            disagreements.append(str(wheel["code"]))
    routes: dict[str, object] = {}
    for route, rows in sorted(
        grouped_by(period_movements, lambda row: f"{row['from_room']}->{row['to_room']}").items()
    ):
        routes[route] = {"movements": len(rows),
                         "wheels": sorted({str(row["wheel"]) for row in rows})}  # fmt: skip
    deposits: dict[str, object] = {}
    for status, rows in sorted(grouped_by(period_reservations, "status").items()):
        deposits[status] = {"reservations": len(rows),
                            "deposit_cents": total_of(rows, "deposit_cents")}  # fmt: skip
    return {
        "reservations": len(period_reservations),
        "by_status": count_by(period_reservations, "status"),
        "deposit_cents": total_of(period_reservations, "deposit_cents"),
        "deposits_by_status": deposits,
        "held_at_period_end": sorted(str(row["code"]) for row in held),
        "held_overdue": sorted(str(row["code"]) for row in held
                               if affinage_day(row, "collect_by") < end),
        "held_deposit_cents": total_of(held, "deposit_cents"),
        "expired_deposit_cents": sum(int_field(row, "deposit_cents")
                                     for row in period_reservations
                                     if row["status"] == "expired"),
        "customers": sorted({str(row["customer_name"]) for row in period_reservations}),
        "hold_days": distribution((affinage_day(row, "collect_by")
                                   - affinage_day(row, "reserved_on")).days
                                  for row in period_reservations),
        "movements": len(period_movements),
        "moved_wheels": sorted({str(row["wheel"]) for row in period_movements}),
        "routes": routes, "room_disagreements": sorted(disagreements),
        "movement_reasons": sorted({str(row["reason"]) for row in period_movements
                                    if row.get("reason")}),
    }  # fmt: skip


def cave_cells(
    rooms: list[Record], readings: list[Record], excursions: list[Record], start: date, end: date
) -> dict[str, object]:
    room_by_code = {str(row["code"]): row for row in rooms}
    period_readings = [
        row
        for row in readings
        if row["status"] == "recorded" and start <= affinage_day(row, "recorded_on") <= end
    ]
    period_excursions = [
        row
        for row in excursions
        if row["status"] == "recorded" and start <= affinage_day(row, "started_on") <= end
    ]

    def temp_deviation(row: Record) -> int | None:
        room = room_by_code.get(str(row["room"]), {})
        target = room.get("temperature_mdeg")
        return int_field(row, "temperature_mdeg") - int(target) if target is not None else None

    def humidity_deviation(row: Record) -> int | None:
        room = room_by_code.get(str(row["room"]), {})
        target = room.get("humidity_bp")
        return int_field(row, "humidity_bp") - int(target) if target is not None else None

    out_of_band = [
        row
        for row in period_readings
        if (temp_deviation(row) is not None and abs(temp_deviation(row) or 0) > TEMP_BAND_MDEG)
        or (
            humidity_deviation(row) is not None
            and abs(humidity_deviation(row) or 0) > HUMIDITY_BAND_BP
        )
    ]
    by_room: dict[str, object] = {}
    for room_code, rows in sorted(grouped_by(period_readings, "room").items()):
        room_out = [row for row in rows if row in out_of_band]
        by_room[room_code] = {
            "readings": len(rows), "out_of_band": len(room_out),
            "out_of_band_bp": ratio_bp_or_none(len(room_out), len(rows)),
            "temperature_mdeg": distribution(int_field(row, "temperature_mdeg") for row in rows),
            "humidity_bp": distribution(int_field(row, "humidity_bp") for row in rows),
            "sources": count_by(rows, "source"),
            "excursions": sum(1 for row in period_excursions if str(row["room"]) == room_code),
        }  # fmt: skip
    return {
        "readings": len(period_readings), "readings_by_source": count_by(period_readings,
                                                                          "source"),
        "temperature_deviation_mdeg": distribution(
            value for row in period_readings if (value := temp_deviation(row)) is not None),
        "humidity_deviation_bp": distribution(
            value for row in period_readings if (value := humidity_deviation(row)) is not None),
        "out_of_band": len(out_of_band),
        "out_of_band_bp": ratio_bp_or_none(len(out_of_band), len(period_readings)),
        "out_of_band_codes": sorted(str(row["code"]) for row in out_of_band),
        "rooms_read": sorted(by_room), "by_room": by_room,
        "excursions": len(period_excursions),
        "excursions_by_cause": count_by(period_excursions, "cause"),
        "excursion_days": distribution((affinage_day(row, "ended_on")
                                        - affinage_day(row, "started_on")).days + 1
                                       for row in period_excursions),
        "wheels_affected": total_of(period_excursions, "wheels_affected"),
        "peak_temperature_mdeg": distribution(int_field(row, "peak_temp_mdeg")
                                              for row in period_excursions),
        "excursion_codes": sorted(str(row["code"]) for row in period_excursions),
    }  # fmt: skip
