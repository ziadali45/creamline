"""Culture propagation analytics: multiplication, generations, dose balance.

Cohort is recorded propagations dated in the period; void rows in
the period stand apart because voiding archives the child lot, so a
void child is not multiplication. Each propagation consumes exactly
one parent dose (the creation hook decrements it), so multiplication
is doses produced per parent dose spent, stated x100 floored.
Generation walks the recorded parent map: a bought-in lot is
generation 0, its propagated child generation 1, and so on; the walk
is cycle-guarded because the map is data, not a proof. Child outcome
and parent state are read as they stand at report time and labelled
as such, never dressed as period-end state. Dose use joins the
period's recorded culture doses by the dosed culture's generation,
so produced-versus-dosed is one balance, not two registers.

Gaps as ``None`` with basis: a dose has no stated size, so no volume
per dose is invented; no viability or activity assay is recorded
for a lot, so propagation success is counted in doses, never as a
survival rate; cultures carry no price, so cost per dose is absent
rather than allocated from a supplier invoice that names no lot.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_storage import propagation_maps
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    sum_by,
)
from creamline.units import date_of, period_bounds, previous_period

_BASIS = {
    "cohort": "recorded propagations dated in period, void apart",
    "multiplication_x100": "doses produced x100 per parent dose spent (one each)",
    "generation": "recorded parent-map depth; bought-in lots are generation 0",
    "child_outcome": "child lots as they stand at report time, not period end",
    "dose_balance": "recorded culture doses dated in period vs doses produced",
    "gaps_none": "dose size, viability, cost per dose (no such fields recorded)",
}


def _n(row: Record, field: str) -> int:
    return int(row[field] or 0)


def _delta_bp(current: int, previous: int) -> int | None:
    if not previous:
        return None
    delta = current - previous
    return delta * 10_000 // previous if delta >= 0 else -((-delta) * 10_000 // previous)


def _generations(codes: list[str], parent_of: dict[str, str]) -> dict[str, int]:
    """Generation per code by walking parents; a cycle stops the walk."""
    found: dict[str, int] = {}
    for code in codes:
        depth, cursor, seen = 0, code, {code}
        while cursor in parent_of and parent_of[cursor] not in seen:
            cursor = parent_of[cursor]
            seen.add(cursor)
            depth += 1
        found[code] = depth
    return found


def _shelf_days(row: Record) -> int:
    start, end = date_of(row["propagated_on"]), date_of(row["child_expires_on"])
    return (end - start).days if start and end else 0


def _named_expiring(rows: list[Record], keep: Callable[[Record, date], bool]) -> list[str]:
    """Sorted active lots whose expiry satisfies the caller's window."""
    return sorted(
        str(r["code"])
        for r in rows
        if r["status"] == "active" and (e := date_of(r["expires_on"])) is not None and keep(r, e)
    )


def _timing(row: Record, cultures: dict[str, Record]) -> tuple[Record, int, int] | None:
    """(propagation, parent age days, parent shelf days left) if dated."""
    parent = cultures[str(row["parent"])]
    when = date_of(row["propagated_on"])
    received, expires = date_of(parent["received_on"]), date_of(parent["expires_on"])
    if not (when and received and expires):
        return None
    return row, (when - received).days, (expires - when).days


def _child_doses(rows: list[Record], cultures: dict[str, Record]) -> int:
    """Doses still held by the cohort's child lots, missing lots apart."""
    return sum(
        _n(cultures[str(r["child_code"])], "doses")
        for r in rows
        if str(r["child_code"]) in cultures
    )


def _cells(
    cohort: list[Record], cultures: dict[str, Record], field: str
) -> dict[str, dict[str, object]]:
    groups = grouped_by(
        cohort, lambda row: str(cultures[str(row["parent"])][field] or "(unstated)")
    )
    cells: dict[str, dict[str, object]] = {}
    for name, rows in sorted(groups.items()):
        produced = sum(_n(row, "doses_produced") for row in rows)
        remaining = _child_doses(rows, cultures)
        cells[name] = {
            "propagations": len(rows),
            "parents": len({str(row["parent"]) for row in rows}),
            "doses_produced": produced,
            "multiplication_x100": produced * 100 // len(rows),
            "child_consumption_bp": ratio_bp_or_none(produced - remaining, produced),
        }
    return cells


def culture_propagation_report(store: Store, period: str) -> dict[str, object]:
    """Multiplication, generation depth, child outcome and dose balance."""
    _start, end = period_bounds(period)
    cultures = {str(row["code"]): row for row in store.all_records("starter_culture")}
    propagations = store.all_records("culture_propagation")
    cohort = [
        row
        for row in propagations
        if str(row["propagated_on"]).startswith(period) and row["status"] == "recorded"
    ]
    voided = [
        row
        for row in propagations
        if str(row["propagated_on"]).startswith(period) and row["status"] == "void"
    ]
    parent_of, children_of = propagation_maps(propagations)
    generation = _generations(sorted(cultures), parent_of)
    produced = sum(_n(row, "doses_produced") for row in cohort)
    parents = sorted({str(row["parent"]) for row in cohort})
    child_codes = [str(r["child_code"]) for r in cohort if str(r["child_code"]) in cultures]
    children = [cultures[code] for code in child_codes]
    child_remaining = sum(_n(row, "doses") for row in children)
    by_generation: dict[str, dict[str, object]] = {}
    for depth, rows in sorted(
        grouped_by(cohort, lambda row: str(generation.get(str(row["child_code"]), 0))).items(),
        key=lambda item: int(item[0]),
    ):
        made = sum(_n(row, "doses_produced") for row in rows)
        left = _child_doses(rows, cultures)
        by_generation[depth] = {
            "propagations": len(rows),
            "doses_produced": made,
            "mean_child_shelf_days": sum(_shelf_days(row) for row in rows) // len(rows),
            "child_doses_remaining": left,
            "child_consumption_bp": ratio_bp_or_none(made - left, made),
        }
    timing = [t for row in cohort if (t := _timing(row, cultures)) is not None]
    parent_ages = [age for _row, age, _left in timing]
    parent_shelf_left = [left for _row, _age, left in timing]
    deepest = max(cohort, key=lambda row: generation.get(str(row["child_code"]), 0), default=None)
    doses = period_rows(store, "culture_dose", "dosed_on", period)
    recorded_doses = [row for row in doses if row["status"] == "recorded"]
    dosed = sum(_n(row, "doses") for row in recorded_doses)
    yoghurt = period_rows(store, "yoghurt_batch", "cultured_on", period)
    cultured = [row for row in yoghurt if row["culture"]]
    active = [row for row in cultures.values() if row["status"] == "active"]
    active_doses = sum(_n(row, "doses") for row in active)
    horizon = end + timedelta(days=30)
    previous = previous_period(period)
    before = [r for r in propagations if str(r["propagated_on"]).startswith(previous)
              and r["status"] == "recorded"]  # fmt: skip
    before_produced = sum(_n(row, "doses_produced") for row in before)
    repeat = {c: n for c, n in sorted(count_by(cohort, "parent").items()) if n >= 2}
    deepest_gen = generation.get(str(deepest["child_code"]), 0) if deepest else None
    return period_report(
        period,
        basis=_BASIS,
        cohort={
            "propagations": len(cohort),
            "void_in_period": len(voided),
            "void_bp_of_dated": ratio_bp_or_none(len(voided), len(cohort) + len(voided)),
            "parents": len(parents),
            "repeat_parents": repeat,
            "doses_produced": produced,
            "doses_produced_per_propagation": distribution(
                _n(row, "doses_produced") for row in cohort
            ),
            "multiplication_x100": produced * 100 // len(cohort) if cohort else None,
            "from_root_parents_bp": ratio_bp_or_none(
                sum(1 for row in cohort if generation.get(str(row["parent"]), 0) == 0),
                len(cohort),
            ),
            "deepest_child": str(deepest["child_code"]) if deepest else None,
            "deepest_generation": deepest_gen,
            "by_generation": by_generation,
            "by_strain": _cells(cohort, cultures, "strain"),
            "by_supplier": _cells(cohort, cultures, "supplier_name"),
        },
        parents={
            "age_days_at_propagation": distribution(parent_ages),
            "shelf_days_left_at_propagation": distribution(parent_shelf_left),
            "propagated_within_7d_of_parent_expiry": sorted(
                str(row["code"]) for row, _age, left in timing if 0 <= left <= 7
            ),
            "now_exhausted": sorted(code for code in parents if _n(cultures[code], "doses") == 0),
            "now_not_active": sorted(
                code for code in parents if cultures[code]["status"] != "active"
            ),
            "doses_remaining_now": distribution(_n(cultures[code], "doses") for code in parents),
        },
        children={
            "found": len(children),
            "missing": sorted(
                str(row["child_code"]) for row in cohort if str(row["child_code"]) not in cultures
            ),
            "by_status_now": dict(sorted(count_by(children, "status").items())),
            "doses_remaining_now": child_remaining,
            "consumption_bp": ratio_bp_or_none(produced - child_remaining, produced),
            "expiring_within_30d_after_period_end": _named_expiring(
                children, lambda _r, e: end < e <= horizon
            ),
            "active_but_expired_at_period_end": _named_expiring(children, lambda _r, e: e < end),
        },
        dose_use={
            "recorded_dose_rows": len(recorded_doses),
            "void_dose_rows": len(doses) - len(recorded_doses),
            "doses_dosed": dosed,
            "batches_dosed": len({str(row["batch"]) for row in recorded_doses}),
            "cultures_dosed": len({str(row["culture"]) for row in recorded_doses}),
            "doses_per_batch": distribution(sum_by(recorded_doses, "batch", "doses").values()),
            "doses_by_culture_generation": dict(
                sorted(
                    sum_by(
                        recorded_doses,
                        lambda row: str(generation.get(str(row["culture"]), 0)),
                        "doses",
                    ).items(),
                    key=lambda item: int(item[0]),
                )
            ),
            "net_produced_minus_dosed": produced - dosed,
            "production_coverage_bp": ratio_bp_or_none(produced, dosed),
            "yoghurt_batches": len(yoghurt),
            "yoghurt_with_culture_bp": ratio_bp_or_none(len(cultured), len(yoghurt)),
            "yoghurt_milk_cultured_bp": ratio_bp_or_none(
                sum(_n(row, "milk_ml") for row in cultured),
                sum(_n(row, "milk_ml") for row in yoghurt),
            ),
            "yoghurt_without_culture": sorted(
                str(row["code"]) for row in yoghurt if not row["culture"]
            ),
        },
        inventory={
            "active_lots": len(active),
            "active_doses": active_doses,
            "active_by_generation": {
                depth: {
                    "lots": len(rows),
                    "doses": sum(_n(row, "doses") for row in rows),
                }
                for depth, rows in sorted(
                    grouped_by(
                        active, lambda row: str(generation.get(str(row["code"]), 0))
                    ).items(),
                    key=lambda item: int(item[0]),
                )
            },
            "top_lot_dose_share_bp": ratio_bp_or_none(
                max((_n(row, "doses") for row in active), default=0), active_doses
            ),
            "root_active_dose_share_bp": ratio_bp_or_none(
                sum(_n(row, "doses") for row in active if generation.get(str(row["code"]), 0) == 0),
                active_doses,
            ),
            "never_propagated_expiring_within_30d": _named_expiring(
                active, lambda r, e: str(r["code"]) not in children_of and e <= horizon
            ),
        },
        previous_period={
            "period": previous,
            "propagations": len(before),
            "doses_produced": before_produced,
            "propagations_delta": len(cohort) - len(before),
            "doses_produced_delta_bp": _delta_bp(produced, before_produced),
        },
        dose_size_ml=None,
        viability_bp=None,
        cost_per_dose_cents=None,
    )
