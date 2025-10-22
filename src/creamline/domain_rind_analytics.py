"""Rind care and wheel movement analytics for one period.

The defect register snapshots unresolved defects today and wheel
history lists one wheel's moves; this is the period computation
behind them. Defects are the detected-in-period cohort with status
as it stands, joined to the wheel's current room and age at
detection, and to prior treatments by wheel and date so a defect
found a fortnight after a wash is not read like one on a wheel never
touched. Treatment intervals end in the period, stale held wheels
are named from their last recorded treatment, and movement flow is
netted per room with drift checked against each wheel's latest
recorded destination. Gaps as ``None``: no treatment material or
cost, coded movement reason, or defect root cause is recorded, so
cost per treatment and why wheels moved are undeterminable.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import (
    codes_where,
    count_by,
    distribution,
    grouped_by,
    period_report,
    ratio_bp_or_none,
)
from creamline.units import date_of, period_bounds, previous_period

dist = distribution
bp = ratio_bp_or_none
_BASIS = {
    "rind": "defects detected in period, status as stands; held wheels aging/ready now",
    "treatments": "recorded treatments; intervals are successive gaps ending in period",
    "movements": "recorded moves in period; drift is current room vs latest destination",
    "gaps": "treatment material/cost, movement reason code, root cause None, unrecorded",
}
Rows = list[Record]
ByCode = dict[str, Record]


def _in(rows: Rows, field: str, period: str) -> Rows:
    return [row for row in rows if str(row[field]).startswith(period)]


def _counts(rows: Rows, field: str) -> dict[str, int]:
    return dict(sorted(count_by(rows, field).items()))


def _rind(defects: Rows, all_defects: Rows, treatments: Rows, all_treatments: Rows,
          held_wheels: Rows, wheels: ByCode, period: str,
          end: date) -> dict[str, object]:  # fmt: skip
    held_codes = [str(row["code"]) for row in held_wheels]
    by_wheel = count_by(defects, "wheel")
    unresolved = [
        r
        for r in all_defects
        if r["status"] in ("open", "treated") and str(r["detected_on"]) <= end.isoformat()
    ]
    resolved_period = [
        r
        for r in all_defects
        if r["status"] == "resolved" and str(r["resolved_on"] or "").startswith(period)
    ]

    def lag(row: Record) -> int | None:
        detected, resolved = date_of(row["detected_on"]), date_of(row["resolved_on"])
        return (resolved - detected).days if detected and resolved else None

    treated_by_wheel = grouped_by(all_treatments, "wheel")
    since_last = {}
    for wheel in held_codes:
        rows = treated_by_wheel.get(wheel, [])
        if rows and (day := date_of(max(str(r["treated_on"]) for r in rows))) is not None:
            since_last[wheel] = (end - day).days
    within = stale_prior = 0
    no_prior = []
    for defect in defects:
        detected = date_of(defect["detected_on"])
        priors = [
            day
            for row in treated_by_wheel.get(str(defect["wheel"]), [])
            if (day := date_of(row["treated_on"])) is not None and detected and day <= detected
        ]
        if not priors or detected is None:
            no_prior.append(str(defect["code"]))
        elif (detected - max(priors)).days <= 14:
            within += 1
        else:
            stale_prior += 1
    period_by_wheel = count_by(treatments, "wheel")

    def room_of(row: Mapping[str, object]) -> str:
        wheel = wheels.get(str(row["wheel"]))
        return str(wheel["room"]) if wheel else "unknown"

    def age_at_detection(row: Record) -> int | None:
        wheel = wheels.get(str(row["wheel"]))
        made = date_of(wheel["made_on"]) if wheel else None
        detected = date_of(row["detected_on"])
        return (detected - made).days if made and detected else None

    intervals = []
    for rows in treated_by_wheel.values():
        days = sorted(d for r in rows if (d := date_of(r["treated_on"])) is not None)
        intervals += [(b - a).days for a, b in pairwise(days) if b.isoformat().startswith(period)]
    return {
        "defects_detected": len(defects),
        "by_severity": _counts(defects, "severity"),
        "by_type": _counts(defects, "defect_type"),
        "by_status": _counts(defects, "status"),
        "critical_bp": bp(sum(r["severity"] == "critical" for r in defects), len(defects)),
        "condemned_bp": bp(sum(r["status"] == "condemned" for r in defects), len(defects)),
        "distinct_wheels": len(by_wheel),
        "repeat_wheels": sorted(w for w, n in by_wheel.items() if n >= 2),
        "defects_per_100_held_wheels_x100": bp(len(defects) * 100, len(held_codes)),
        "cohort_resolution_lag_days": dist(
            v for r in defects if r["status"] == "resolved" and (v := lag(r)) is not None
        ),
        "resolved_in_period": len(resolved_period),
        "resolved_in_period_lag_days": dist(
            v for r in resolved_period if (v := lag(r)) is not None
        ),
        "unresolved_at_period_end": len(unresolved),
        "unresolved_age_days": dist(
            (end - day).days for r in unresolved if (day := date_of(r["detected_on"])) is not None
        ),
        "critical_unresolved": codes_where(unresolved, lambda r: r["severity"] == "critical"),
        "treatments_in_period": len(treatments),
        "treatments_by_type": _counts(treatments, "treatment"),
        "distinct_wheels_treated": len(period_by_wheel),
        "treatments_per_treated_wheel": dist(period_by_wheel.values()),
        "held_wheels_never_treated": sorted(w for w in held_codes if w not in treated_by_wheel),
        "days_since_last_treatment_held": dist(since_last.values()),
        "held_untreated_over_30d": sorted(w for w, d in since_last.items() if d > 30),
        "defects_within_14d_after_treatment": within,
        "defects_over_14d_after_prior_treatment": stale_prior,
        "defects_without_prior_treatment": sorted(no_prior),
        "defects_by_current_room": dict(sorted(count_by(defects, room_of).items())),
        "treatments_by_current_room": dict(sorted(count_by(treatments, room_of).items())),
        "wheel_age_at_detection_days": dist(
            v for r in defects if (v := age_at_detection(r)) is not None
        ),
        "treatment_interval_days_ending_in_period": dist(intervals),
    }


def _movements(moves: Rows, all_moves: Rows, wheels: ByCode, rooms: ByCode,
               held: Rows, void: int, end: date) -> dict[str, object]:  # fmt: skip
    into = count_by(moves, "to_room")
    out_of, by_wheel = count_by(moves, "from_room"), count_by(moves, "wheel")
    latest: dict[str, Record] = {}
    for move in sorted(all_moves, key=lambda r: (str(r["moved_on"]), str(r["code"]))):
        if str(move["moved_on"]) <= end.isoformat():
            latest[str(move["wheel"])] = move
    flow = count_by(moves, lambda r: f"{r['from_room']}->{r['to_room']}")
    dwell = [
        (end - day).days
        for wheel in held
        if (row := latest.get(str(wheel["code"]))) is not None
        and (day := date_of(row["moved_on"])) is not None
    ]
    return {
        "recorded_moves": len(moves),
        "void_moves": void,
        "flow": dict(sorted(flow.items())),
        "net_by_room": {
            room: into.get(room, 0) - out_of.get(room, 0)
            for room in sorted(set(into) | set(out_of))
        },
        "distinct_wheels_moved": len(by_wheel),
        "repeat_movers": sorted(w for w, n in by_wheel.items() if n >= 2),
        "into_non_active_rooms": sorted(
            str(r["code"])
            for r in moves
            if (room := rooms.get(str(r["to_room"]))) is not None and room["status"] != "active"
        ),
        "top_flow_share_bp": bp(max(flow.values(), default=0), len(moves)),
        "days_since_last_move_held": dist(dwell),
        "held_never_moved": sorted(str(w["code"]) for w in held if str(w["code"]) not in latest),
        "room_drift_wheels": sorted(
            w for w, row in latest.items() if w in wheels and wheels[w]["room"] != row["to_room"]
        ),
    }


def rind_care_report(store: Store, period: str) -> dict[str, object]:
    """Defect cohort, treatment cover and intervals, movement flow."""
    _start, end = period_bounds(period)
    rooms = {str(r["code"]): r for r in store.all_records("aging_room")}
    wheels = {str(r["code"]): r for r in store.all_records("cheese_wheel")}
    held = [r for r in wheels.values() if r["status"] in ("aging", "ready")]
    defects_all = store.all_records("rind_defect")
    treatments_all = [r for r in store.all_records("rind_treatment") if r["status"] == "recorded"]
    moves_every = store.all_records("wheel_movement")
    moves_all = [r for r in moves_every if r["status"] == "recorded"]
    moves = _in(moves_all, "moved_on", period)
    previous = previous_period(period)
    cohorts = (
        ("defects", defects_all, "detected_on"),
        ("treatments", treatments_all, "treated_on"),
        ("moves", moves_all, "moved_on"),
    )
    void_moves = sum(r["status"] == "void" for r in _in(moves_every, "moved_on", period))
    return period_report(
        period,
        basis=_BASIS,
        rind=_rind(
            _in(defects_all, "detected_on", period),
            defects_all,
            _in(treatments_all, "treated_on", period),
            treatments_all,
            held,
            wheels,
            period,
            end,
        ),
        movements=_movements(moves, moves_all, wheels, rooms, held, void_moves, end),
        previous_period={
            "period": previous,
            **{
                f"{name}_delta": len(_in(rows, field, period)) - len(_in(rows, field, previous))
                for name, rows, field in cohorts
            },
        },
        treatment_material_cost_cents=None,
        movement_reason_code=None,
        defect_root_cause=None,
    )
