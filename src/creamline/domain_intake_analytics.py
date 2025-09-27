"""Intake dock analytics: flow, headroom, tests, notices, slots.

Cohort: loads received in the period, status as it stands;
archived apart (reached from rejected and processed alike).
Failure kinds are ``acceptance_failure_parts`` -- the acceptance
transition's own predicates, as records stand now, so a supplier
suspended after acceptance shows on a paid load, named.
Limit utilisation is value x 10000 // limit; near is 8000..10000.

Gaps as ``None`` with basis: no arrival clock time (window
adherence, unloading minutes undeterminable), no dock bay
recorded (bay utilisation undeterminable). Slot capacity is the
summed active capacity per supplier-weekday; a slot without
capacity adds window minutes but no capacity denominator.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_intake import (
    MAX_BACTERIAL,
    MAX_SOMATIC_CELL,
    MAX_TEMPERATURE_MDEG,
    acceptance_failure_parts,
)
from creamline.domain_suppliers import load_volume_ml, paid_loads
from creamline.store_api import Store
from creamline.summaries import (
    codes_where,
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
)
from creamline.units import WEEKDAYS, minutes_of_day, period_bounds, previous_period, ratio_bp

_KINDS = ("supplier_inactive", "temperature", "antibiotic", "somatic_cell", "bacterial",
          "composition_missing")  # fmt: skip
_LIMITS = (("temperature", "temperature_mdeg", MAX_TEMPERATURE_MDEG),
           ("somatic_cell", "somatic_cell_count", MAX_SOMATIC_CELL),
           ("bacterial", "bacterial_count", MAX_BACTERIAL))  # fmt: skip


def _day(row: Record, field: str = "received_on") -> date:
    return date.fromisoformat(str(row[field]))


def _cell(rows: list[Record], total: int) -> dict[str, object]:
    volume = load_volume_ml(rows)
    return {"loads": len(rows), "volume_ml": volume,
            "volume_share_bp": ratio_bp_or_none(volume, total)}  # fmt: skip


def _cells(groups: dict[str, list[Record]], total: int) -> dict[str, object]:
    return {key: _cell(groups[key], total) for key in sorted(groups)}


def _codes(parts: dict[str, list[str]], loads: dict[str, Record], *status: str) -> list[str]:
    return sorted(c for c, found in parts.items() if found and loads[c]["status"] in status)


def _limit_cell(rows: list[Record], field: str, limit: int) -> dict[str, object]:
    bp = {str(r["code"]): int(r[field] or 0) * 10_000 // limit for r in rows}
    worst = max(rows, key=lambda r: int(r[field] or 0), default=None)
    return {
        "limit": limit,
        "utilisation_bp": distribution(bp.values()),
        "headroom": distribution(limit - int(r[field] or 0) for r in rows),
        "near_limit_loads": sorted(c for c, v in bp.items() if 8000 <= v <= 10_000),
        "over_limit_loads": sorted(c for c, v in bp.items() if v > 10_000),
        "worst_load": worst["code"] if worst else None,
        "worst_value": int(worst[field] or 0) if worst else None,
    }


def _lag(rows: list[Record], loads: dict[str, Record], field: str) -> dict[str, object]:
    lags = {str(r["code"]): (_day(r, field) - _day(loads[str(r["intake"])])).days for r in rows}
    return {"lag_days": distribution(lags.values()),
            "same_day": sum(1 for lag in lags.values() if lag == 0),
            "before_received": sorted(c for c, lag in lags.items() if lag < 0)}  # fmt: skip


def _daily(loads: list[Record], start: date, end: date) -> dict[str, object]:
    by_day = grouped_by(loads, "received_on")
    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    counts = {d: len(by_day.get(d.isoformat(), [])) for d in days}
    volumes = {d: load_volume_ml(by_day.get(d.isoformat(), [])) for d in days}
    busiest = max(days, key=lambda d: (counts[d], volumes[d]))
    total, weekend = load_volume_ml(loads), sum(v for d, v in volumes.items() if d.weekday() >= 5)
    by_weekday = grouped_by(loads, lambda r: WEEKDAYS[_day(r).weekday()])
    return {
        "calendar_days": len(days),
        "active_days": sum(1 for d in days if counts[d]),
        "loads_per_day": distribution(counts.values()),
        "volume_ml_per_day": distribution(volumes.values()),
        "busiest_day": busiest.isoformat(),
        "busiest_day_loads": counts[busiest],
        "busiest_day_volume_ml": volumes[busiest],
        "weekend_volume_ml": weekend,
        "weekend_volume_share_bp": ratio_bp_or_none(weekend, total),
        "by_weekday": [{"weekday": n, **_cell(by_weekday.get(n, []), total)} for n in WEEKDAYS],
    }


def _identity(loads: list[Record]) -> dict[str, object]:
    tankers = grouped_by([r for r in loads if r["tanker"]], "tanker")
    seals = grouped_by([r for r in loads if r["seal_number"]], "seal_number")
    ranked = sorted(tankers.items(), key=lambda item: (-load_volume_ml(item[1]), item[0]))
    sealed = sum(len(group) for group in seals.values())
    return {
        "distinct_tankers": len(tankers),
        "unnamed_tanker_loads": codes_where(loads, lambda r: not r["tanker"]),
        "busiest_tanker": ranked[0][0] if ranked else None,
        "busiest_tanker_volume_ml": load_volume_ml(ranked[0][1]) if ranked else 0,
        "sealed_loads": sealed,
        "seal_coverage_bp": ratio_bp_or_none(sealed, len(loads)),
        "duplicate_seals": [
            {"seal_number": seal, "loads": sorted(str(r["code"]) for r in group)}
            for seal, group in sorted(seals.items())
            if len(group) > 1
        ],
    }


def _failures(store: Store, loads: list[Record]) -> dict[str, object]:
    suppliers = records_by_code(store, "supplier")
    parts = {str(r["code"]): [k for k, _m in acceptance_failure_parts(store, r, suppliers)]
             for r in loads}  # fmt: skip
    by_code = {str(r["code"]): r for r in loads}

    def kind_cell(kind: str) -> dict[str, object]:
        failing = [by_code[c] for c, found in parts.items() if kind in found]
        return {"loads": len(failing), "volume_ml": load_volume_ml(failing)}

    clean = sum(1 for found in parts.values() if not found)
    return {
        "by_kind": {kind: kind_cell(kind) for kind in _KINDS},
        "failures_per_load": distribution(len(found) for found in parts.values()),
        "clean_loads": clean,
        "clean_share_bp": ratio_bp_or_none(clean, len(loads)),
        "failing_received_loads": _codes(parts, by_code, "received"),
        "failing_paid_loads": _codes(parts, by_code, "accepted", "processed"),
        "limits": {name: _limit_cell(loads, field, limit) for name, field, limit in _LIMITS},
        "antibiotic": _cells(grouped_by(loads, "antibiotic"), load_volume_ml(loads)),
        "fat_missing_loads": codes_where(loads, lambda r: not int(r["fat_bp"] or 0)),
        "protein_missing_loads": codes_where(loads, lambda r: not int(r["protein_bp"] or 0)),
    }


def _type_cell(group: list[Record]) -> dict[str, object]:
    passed = sum(1 for r in group if r["passed"])
    verified = sum(1 for r in group if r["status"] == "verified")
    return {"tests": len(group), "passed": passed,
            "pass_bp": ratio_bp_or_none(passed, len(group)),
            "verified_bp": ratio_bp_or_none(verified, len(group)),
            "result_value": distribution(int(r["result_value"] or 0) for r in group)}  # fmt: skip


def _tests(store: Store, loads: list[Record]) -> dict[str, object]:
    by_code = {str(r["code"]): r for r in loads}
    rows = [r for r in store.all_records("intake_test") if str(r["intake"]) in by_code]
    kept = [r for r in rows if r["status"] != "void"]
    tested = {str(r["intake"]) for r in kept}
    pairs = count_by(kept, lambda r: f"{r['intake']}:{r['test_type']}")
    return {
        "tests": len(kept),
        "void_tests": len(rows) - len(kept),
        "by_type": {n: _type_cell(g) for n, g in sorted(grouped_by(kept, "test_type").items())},
        "loads_tested": len(tested),
        "test_coverage_bp": ratio_bp_or_none(len(tested), len(loads)),
        "untested_loads": sorted(set(by_code) - tested),
        "failed_tests_on_paid_loads": sorted(
            {
                str(r["intake"])
                for r in kept
                if not r["passed"]
                and by_code[str(r["intake"])]["status"] in ("accepted", "processed")
            }
        ),
        "repeat_load_type_pairs": sorted(pair for pair, n in pairs.items() if n > 1),
        **_lag(kept, by_code, "tested_on"),
    }


def _notices(store: Store, loads: list[Record]) -> dict[str, object]:
    by_code = {str(r["code"]): r for r in loads}
    rows = [r for r in store.all_records("rejection_notice") if str(r["intake"]) in by_code]
    noticed = {str(r["intake"]) for r in rows}
    rejected = [r for r in loads if r["status"] == "rejected"]

    def disposition(group: list[Record]) -> dict[str, object]:
        distinct = {str(r["intake"]): by_code[str(r["intake"])] for r in group}
        return {"notices": len(group), "loads": len(distinct),
                "volume_ml": load_volume_ml(list(distinct.values()))}  # fmt: skip

    per_load = count_by(rows, "intake")
    return {
        "notices": len(rows),
        "by_disposition": {
            n: disposition(g) for n, g in sorted(grouped_by(rows, "disposition").items())
        },
        "rejected_loads": len(rejected),
        "rejected_with_notice_bp": ratio_bp_or_none(
            sum(1 for r in rejected if str(r["code"]) in noticed), len(rejected)
        ),
        "rejected_without_notice": codes_where(rejected, lambda r: str(r["code"]) not in noticed),
        "notices_on_unrejected_loads": sorted(
            c for c in noticed if by_code[c]["status"] not in ("rejected", "archived")
        ),
        "multiple_notice_loads": sorted(c for c, n in per_load.items() if n > 1),
        **_lag(rows, by_code, "notified_on"),
    }


def _slots(store: Store, loads: list[Record], start: date, end: date) -> dict[str, object]:
    active = [r for r in store.all_records("delivery_slot") if r["status"] == "active"]
    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    occurs = {name: sum(1 for d in days if WEEKDAYS[d.weekday()] == name) for name in WEEKDAYS}
    capacity: dict[tuple[str, str], int] = {}
    window = expected = 0
    for slot in active:
        key = (str(slot["supplier"]), str(slot["weekday"]))
        capacity[key] = capacity.get(key, 0) + int(slot["capacity_ml"] or 0)
        window += minutes_of_day(slot["window_end"], "window_end") - minutes_of_day(
            slot["window_start"], "window_start"
        )
        expected += int(slot["capacity_ml"] or 0) * occurs[key[1]]
    slotted = [r for r in loads if (str(r["supplier"]), WEEKDAYS[_day(r).weekday()]) in capacity]
    over = []
    for group in grouped_by(loads, lambda r: f"{r['supplier']}|{r['received_on']}").values():
        first, volume = group[0], load_volume_ml(group)
        cap = capacity.get((str(first["supplier"]), WEEKDAYS[_day(first).weekday()]), 0)
        if cap and volume > cap:
            over.append({"supplier": first["supplier"], "date": first["received_on"],
                         "volume_ml": volume, "capacity_ml": cap,
                         "excess_ml": volume - cap})  # fmt: skip
    delivering = {str(r["supplier"]) for r in loads}
    slotted_suppliers = {str(s["supplier"]) for s in active}
    return {
        "active_slots": len(active),
        "slots_without_capacity": codes_where(active, lambda r: not int(r["capacity_ml"] or 0)),
        "weekly_window_minutes": window,
        "expected_capacity_ml": expected,
        "slotted_volume_ml": load_volume_ml(slotted),
        "capacity_utilisation_bp": ratio_bp_or_none(load_volume_ml(slotted), expected),
        "unslotted_loads": len(loads) - len(slotted),
        "unslotted_volume_ml": load_volume_ml(loads) - load_volume_ml(slotted),
        "over_capacity_supplier_days": sorted(
            over, key=lambda r: (str(r["date"]), str(r["supplier"]))
        ),
        "delivering_without_slot": sorted(delivering - slotted_suppliers),
        "slotted_not_delivering": sorted(slotted_suppliers - delivering),
    }


def _delta(now: int, before: int) -> dict[str, object]:
    return {"current": now, "previous": before, "delta": now - before,
            "delta_bp": ratio_bp(now - before, before) if before else None}  # fmt: skip


def intake_dock_report(store: Store, period: str) -> dict[str, object]:
    """Dock flow and quality headroom for loads received in a period."""
    start, end = period_bounds(period)
    loads = period_rows(store, "milk_intake", "received_on", period)
    previous = period_rows(store, "milk_intake", "received_on", previous_period(period))
    total, paid = load_volume_ml(loads), paid_loads(loads)
    return period_report(
        period,
        loads=len(loads),
        volume_ml=total,
        by_status=_cells(grouped_by(loads, "status"), total),
        paid=_cell(paid, total),
        load_size_ml=distribution(int(r["volume_ml"] or 0) for r in loads),
        paid_load_size_ml=distribution(int(r["volume_ml"] or 0) for r in paid),
        daily=_daily(loads, start, end),
        identity=_identity(loads),
        acceptance=_failures(store, loads),
        tests=_tests(store, loads),
        notices=_notices(store, loads),
        slots=_slots(store, loads, start, end),
        loads_vs_previous=_delta(len(loads), len(previous)),
        volume_vs_previous=_delta(total, load_volume_ml(previous)),
        paid_volume_vs_previous=_delta(load_volume_ml(paid), load_volume_ml(paid_loads(previous))),
        arrival_window_adherence_bp=None,
        unloading_minutes=None,
        dock_bay_utilisation_bp=None,
        basis={
            "arrival_window_adherence_bp": "no arrival clock time is recorded on a load",
            "unloading_minutes": "no dock start or finish time is recorded",
            "dock_bay_utilisation_bp": "no dock bay is recorded on a load or slot",
            "slot_capacity": "summed active slot capacity per supplier-weekday",
        },
    )
