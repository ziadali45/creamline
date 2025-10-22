"""Cave climate analytics: reading deviation and excursion severity.

The excursions list names single out-of-band readings and cave health
registers excursion rows by room and cause; this is the period
computation behind them. Readings are judged only where the room
states both targets, so an unjudged room never inflates the in-band
share, and severity bands are stated in multiples of the tolerance
so a marginal drift is not read as a cooler failure. Excursion
severity is degree-days (peak excess over target times inclusive
duration), clipped room-days are unioned so overlapping excursions
cannot double-count a day, and corroboration needs a judged
out-of-band reading in the room inside the window. Gaps as ``None``:
no sensor calibration record or reading clock is recorded, so drift
of the instrument itself and within-day profiles are undeterminable.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import pairwise

from creamline.declarations import Record
from creamline.domain_affinage import (
    HUMIDITY_TOLERANCE_BP,
    TEMPERATURE_TOLERANCE_MDEG,
    deviations_out_of_band,
    excursion_degrees_above_target,
    excursion_duration_days,
    reading_deviations,
)
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    ratio_bp_or_none,
)
from creamline.units import date_of, period_bounds, previous_period, stored_int_field

TEMP_TOL = TEMPERATURE_TOLERANCE_MDEG
HUM_TOL = HUMIDITY_TOLERANCE_BP
out_of_band = deviations_out_of_band
excess_of = excursion_degrees_above_target
duration = excursion_duration_days
deviations_of = reading_deviations
dist = distribution
bp = ratio_bp_or_none
_n = stored_int_field
_BASIS = {
    "climate": "recorded readings in period; judged only where room states both targets",
    "excursions": "degree-days peak excess x duration; union room-days clipped to period",
    "corroboration": "judged out-of-band reading in the room inside the excursion window",
    "gaps": "sensor calibration and hourly profile None, neither is recorded",
}
Judged = tuple[Record, tuple[int, int]]
Rows = list[Record]
ByCode = dict[str, Record]


def _in(rows: Rows, field: str, period: str) -> Rows:
    return [row for row in rows if str(row[field]).startswith(period)]


def _judged(readings: Rows, rooms: ByCode) -> tuple[list[Judged], Rows]:
    judged, unjudged = [], []
    for row in readings:
        room = rooms.get(str(row["room"]))
        dev = deviations_of(row, room) if room else None
        (unjudged.append(row) if dev is None else judged.append((row, dev)))
    return judged, unjudged


def _out(judged: list[Judged]) -> list[Judged]:
    return [(row, dev) for row, dev in judged if out_of_band(dev)]


def _climate(readings: Rows, judged: list[Judged], unjudged: Rows, void: int,
             rooms: ByCode, start: date, end: date) -> dict[str, object]:  # fmt: skip
    out = _out(judged)
    temp_out = [(r, d) for r, d in judged if abs(d[0]) > TEMP_TOL]
    hum_out = [(r, d) for r, d in judged if abs(d[1]) > HUM_TOL]
    by_source = {}
    for source, rows in sorted(grouped_by(readings, "source").items()):
        sj = [(r, d) for r, d in judged if r["source"] == source]
        by_source[source] = {
            "readings": len(rows),
            "judged": len(sj),
            "out_of_band": len(_out(sj)),
            "out_of_band_bp": bp(len(_out(sj)), len(sj)),
        }
    dev_by_room: dict[str, list[tuple[int, int]]] = {}
    for row, dev in judged:
        dev_by_room.setdefault(str(row["room"]), []).append(dev)
    by_room = {}
    for room, rows in sorted(grouped_by(readings, "room").items()):
        devs = dev_by_room.get(room, [])
        flags = [out_of_band(d) for d in devs]
        streak = longest = 0
        for flag in flags:
            streak = streak + 1 if flag else 0
            longest = max(longest, streak)
        dates = sorted({str(r["recorded_on"]) for r in rows})
        parsed = [d for text in dates if (d := date_of(text)) is not None]
        run = longest_run = 0
        previous_day = None
        for day in parsed:
            run = run + 1 if previous_day and (day - previous_day).days == 1 else 1
            longest_run = max(longest_run, run)
            previous_day = day
        last = date_of(dates[-1]) if dates else None
        by_room[room] = {
            "readings": len(rows),
            "judged": len(devs),
            "distinct_days": len(dates),
            "coverage_bp": bp(len(dates), (end - start).days + 1),
            "out_of_band": sum(flags),
            "out_of_band_bp": bp(sum(flags), len(flags)),
            "mean_temp_dev_mdeg": sum(d[0] for d in devs) // len(devs) if devs else None,
            "max_abs_temp_dev_mdeg": max((abs(d[0]) for d in devs), default=None),
            "max_gap_days": max(((b - a).days for a, b in pairwise(parsed)), default=None),
            "days_since_last_reading": (end - last).days if last else None,
            "longest_out_of_band_streak": longest,
            "longest_daily_reading_run": longest_run,
            "ending_out_of_band": bool(flags and flags[-1]),
        }

    def bands(index: int, tolerance: int) -> dict[str, int]:
        values = [abs(dev[index]) for _row, dev in judged]
        return {
            "within_tolerance": sum(v <= tolerance for v in values),
            "tolerance_to_double": sum(tolerance < v <= 2 * tolerance for v in values),
            "over_double_tolerance": sum(v > 2 * tolerance for v in values),
        }

    room_days = count_by(readings, lambda r: f"{r['room']}|{r['recorded_on']}")
    gaps = []
    for rows in grouped_by(readings, "room").values():
        days = sorted(d for r in rows if (d := date_of(r["recorded_on"])) is not None)
        gaps += [(b - a).days for a, b in pairwise(days)]
    return {
        "recorded_readings": len(readings),
        "void_readings": void,
        "judged_readings": len(judged),
        "unjudged_readings": len(unjudged),
        "rooms_without_targets": sorted({str(r["room"]) for r in unjudged}),
        "in_band_bp": bp(len(judged) - len(out), len(judged)),
        "out_of_band_bp": bp(len(out), len(judged)),
        "temp_deviation_mdeg": dist(d[0] for _r, d in judged),
        "humidity_deviation_bp": dist(d[1] for _r, d in judged),
        "direction": {
            "too_warm": sum(d[0] > 0 for _r, d in temp_out),
            "too_cold": sum(d[0] < 0 for _r, d in temp_out),
            "too_dry": sum(d[1] < 0 for _r, d in hum_out),
            "too_wet": sum(d[1] > 0 for _r, d in hum_out),
            "both_out": len({id(r) for r, _d in temp_out} & {id(r) for r, _d in hum_out}),
            "temperature_only": len(out) - len(hum_out),
            "humidity_only": len(out) - len(temp_out),
        },
        "severity_bands": {
            "temperature": bands(0, TEMP_TOL),
            "humidity": bands(1, HUM_TOL),
        },
        "readings_per_room_day": dist(room_days.values()),
        "by_source": by_source,
        "by_room": by_room,
        "reading_gap_days": dist(gaps),
        "rooms_without_period_readings": sorted(set(rooms) - {str(r["room"]) for r in readings}),
    }


def _excursions(cohort: Rows, intersecting: Rows, rooms: ByCode, out_dates: dict[str, list[date]],
                held: int, start: date, end: date) -> dict[str, object]:  # fmt: skip
    def degree_days(row: Record) -> int | None:
        room = rooms.get(str(row["room"]))
        if room is None or room["temperature_mdeg"] is None:
            return None
        excess = excess_of(row, room)
        return excess * duration(row) if excess is not None else None

    by_cause = {
        cause: {
            "excursions": len(rows),
            "duration_days": sum(duration(r) for r in rows),
            "wheels_affected": sum(_n(r, "wheels_affected") for r in rows),
            "degree_days_mdeg": sum(degree_days(r) or 0 for r in rows),
        }
        for cause, rows in sorted(grouped_by(cohort, "cause").items())
    }
    room_days: set[tuple[str, date]] = set()
    seen: dict[str, set[date]] = {}
    overlap: set[str] = set()
    for row in intersecting:
        first = max(date_of(row["started_on"]) or start, start)
        last = min(date_of(row["ended_on"]) or end, end)
        days = {first + timedelta(days=i) for i in range(max(0, (last - first).days + 1))}
        if seen.setdefault(str(row["room"]), set()) & days:
            overlap.add(str(row["room"]))
        seen[str(row["room"])] |= days
        room_days |= {(str(row["room"]), day) for day in days}
    corroborated: list[str] = []
    uncorroborated: list[str] = []
    for row in cohort:
        win_start, win_end = date_of(row["started_on"]), date_of(row["ended_on"])
        hit = bool(
            win_start
            and win_end
            and any(win_start <= d <= win_end for d in out_dates.get(str(row["room"]), []))
        )
        (corroborated if hit else uncorroborated).append(str(row["code"]))
    affected = sum(_n(row, "wheels_affected") for row in cohort)
    room_cause = count_by(cohort, lambda r: f"{r['room']}/{r['cause']}")
    degree_total = sum(degree_days(r) or 0 for r in cohort)
    top_cause = max((int(str(cell["degree_days_mdeg"])) for cell in by_cause.values()), default=0)
    return {
        "started_in_period": len(cohort),
        "duration_days": dist(duration(r) for r in cohort),
        "degree_days_mdeg": dist(v for r in cohort if (v := degree_days(r)) is not None),
        "unjudged_without_room_target": sorted(
            str(r["code"]) for r in cohort if degree_days(r) is None
        ),
        "by_cause": by_cause,
        "wheels_affected_sum": affected,
        "wheels_affected_per_held_bp": bp(affected, held),
        "union_room_days_in_period": len(room_days),
        "union_room_days_bp_of_room_period": bp(
            len(room_days), len(rooms) * ((end - start).days + 1)
        ),
        "repeat_room_causes": sorted(k for k, n in room_cause.items() if n >= 2),
        "top_cause_degree_days_share_bp": bp(top_cause, degree_total),
        "wheels_affected_per_excursion": dist(_n(r, "wheels_affected") for r in cohort),
        "rooms_with_overlapping": sorted(overlap),
        "carried_into_period": sorted(
            str(r["code"]) for r in intersecting if str(r["started_on"]) < start.isoformat()
        ),
        "open_at_period_end": sorted(
            str(r["code"]) for r in intersecting if str(r["ended_on"]) > end.isoformat()
        ),
        "corroborated": sorted(corroborated),
        "without_corroborating": sorted(uncorroborated),
    }


def cave_climate_report(store: Store, period: str) -> dict[str, object]:
    """Reading deviation, coverage and streaks; excursion degree-days."""
    start, end = period_bounds(period)
    rooms = {str(r["code"]): r for r in store.all_records("aging_room")}
    held = [r for r in store.all_records("cheese_wheel") if r["status"] in ("aging", "ready")]
    readings_all = store.all_records("cave_reading")
    readings = sorted(
        (r for r in _in(readings_all, "recorded_on", period) if r["status"] == "recorded"),
        key=lambda r: (str(r["recorded_on"]), str(r["code"])),
    )
    judged, unjudged = _judged(readings, rooms)
    out_dates: dict[str, list[date]] = {}
    for row, _dev in _out(judged):
        if (day := date_of(row["recorded_on"])) is not None:
            out_dates.setdefault(str(row["room"]), []).append(day)
    excursions = [r for r in store.all_records("cave_excursion") if r["status"] == "recorded"]
    intersecting = [
        r
        for r in excursions
        if str(r["started_on"]) <= end.isoformat() and str(r["ended_on"]) >= start.isoformat()
    ]
    previous = previous_period(period)
    prev_readings = [
        r for r in _in(readings_all, "recorded_on", previous) if r["status"] == "recorded"
    ]
    prev_judged, _prev_unjudged = _judged(prev_readings, rooms)
    out_bp = bp(len(_out(judged)), len(judged))
    prev_out_bp = bp(len(_out(prev_judged)), len(prev_judged))
    void_readings = sum(r["status"] == "void" for r in _in(readings_all, "recorded_on", period))
    return period_report(
        period,
        basis=_BASIS,
        climate=_climate(readings, judged, unjudged, void_readings, rooms, start, end),
        excursions=_excursions(
            _in(excursions, "started_on", period),
            intersecting,
            rooms,
            out_dates,
            len(held),
            start,
            end,
        ),
        previous_period={
            "period": previous,
            "recorded_readings": len(prev_readings),
            "readings_delta": len(readings) - len(prev_readings),
            "out_of_band_bp": prev_out_bp,
            "out_of_band_bp_delta": (
                out_bp - prev_out_bp if out_bp is not None and prev_out_bp is not None else None
            ),
            "excursions_started": len(_in(excursions, "started_on", previous)),
            "excursions_delta": len(_in(excursions, "started_on", period))
            - len(_in(excursions, "started_on", previous)),
        },
        sensor_calibration_drift=None,
        hourly_temperature_profile=None,
    )
