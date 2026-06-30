"""CIP trend and chemical-efficiency analytics over existing records.

Basis and named gaps: runs carry measured concentration/temperature, so deviation is
measured minus recipe target (concentration bp) and measured minus recipe minimum
(temperature mdeg; a floor, not a target). Failure modes are recomputed with
``validation_failures``. Lots carry no price field, so cost per cycle is ``None`` with
the gap named; doses carry no date, so period/equipment come from the CIP cycle; stock
checks carry no re-measured concentration, so decay is counted shrinkage, the measurable
proxy. Alarms carry dates only, so time to close is whole days. Recovery is reused over
recovered. Void rows never reach a figure; each entity is scanned once, joined in memory.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from creamline import summaries as _s
from creamline.declarations import Record
from creamline.domain_cip_reports import failure_modes, grouped_pass_rates, pass_cell, reuse_cell
from creamline.domain_operations_plant import achieved_concentration_bp
from creamline.store_api import Store
from creamline.summaries import ordered_by
from creamline.units import (
    date_of,
    mean_of,
    per_of,
    period_bounds,
    previous_period,
    ratio_bp,
    stored_int_field,
)

FAILURE_MODES = ("concentration", "temperature", "contact", "rinse_ph")


def _streak_row(equipment: str, group: list[Record]) -> dict[str, object]:
    ordered = ordered_by(group, "run_on")
    longest = trailing = 0
    for run in ordered:
        trailing = 0 if run["passed"] else trailing + 1
        longest = max(longest, trailing)
    row: dict[str, object] = {"equipment": equipment, **pass_cell(ordered)}
    row.update(trailing_failure_streak=trailing, longest_failure_streak=longest)
    row.update(last_run_on=ordered[-1]["run_on"], last_run_passed=bool(ordered[-1]["passed"]))
    return row


def _deviations(runs: list[Record], recipes: dict[str, Record]) -> dict[str, object]:
    joined = [(recipes[str(r["recipe"])], r) for r in runs if str(r["recipe"]) in recipes]
    conc = [
        stored_int_field(run, "measured_concentration_bp")
        - stored_int_field(recipe, "target_concentration_bp")
        for recipe, run in joined
    ]
    temp = [
        stored_int_field(run, "measured_temperature_mdeg")
        - stored_int_field(recipe, "min_temperature_mdeg")
        for recipe, run in joined
    ]
    cip_out: dict[str, object] = {"measured_runs": len(joined)}
    cip_out["mean_concentration_deviation_bp"] = mean_of(conc)
    cip_out["mean_abs_concentration_deviation_bp"] = mean_of([abs(d) for d in conc])
    cip_out["mean_temperature_above_min_mdeg"] = mean_of(temp)
    cip_out["mean_abs_temperature_deviation_mdeg"] = mean_of([abs(d) for d in temp])
    return cip_out


def _recipe_row(recipe: Record, last_pass: dict[str, Record], cip_end: date) -> dict[str, object]:
    code = str(recipe["code"])
    passed_on = date_of(last_pass[code]["run_on"]) if code in last_pass else None
    row: dict[str, object] = {"recipe": code, "circuit": recipe["circuit"]}
    row.update(chemical=recipe["chemical"], never_succeeded=passed_on is None)
    row.update(
        last_success_on=passed_on.isoformat() if passed_on else None,
        days_since_last_success=(cip_end - passed_on).days if passed_on else None,
    )
    return row


def validation_trend_report(store: Store, period: str) -> dict[str, object]:
    """Pass trend, failure modes, streaks, and stale recipes for a period."""
    _cip_start, cip_end = period_bounds(period)
    recipes = _s.records_by_code(store, "cip_recipe")
    all_runs = [r for r in store.all_records("cip_validation_run") if r["status"] != "void"]
    runs = _s.in_period(all_runs, "run_on", period)
    previous = [r for r in all_runs if str(r["run_on"]).startswith(previous_period(period))]
    failed = [r for r in runs if not r["passed"]]
    modes = {mode: 0 for mode in FAILURE_MODES}
    for row in failed:
        recipe = recipes.get(str(row["recipe"]))
        for mode in failure_modes(recipe, row) if recipe else []:
            modes[mode] += 1
    by_equipment = grouped_pass_rates(runs, "equipment")
    repeats = _s.ranked_by(
        [
            {"equipment": name, "failed_runs": c["runs"] - c["passed"], **c}
            for name, c in by_equipment.items()
            if c["runs"] - c["passed"] >= 2
        ],
        "failed_runs",
    )
    streaks = sorted(
        (_streak_row(name, group) for name, group in _s.grouped_by(runs, "equipment").items()),
        key=lambda r: (
            -int(str(r["trailing_failure_streak"])),
            -int(str(r["longest_failure_streak"])),
            str(r["equipment"]),
        ),
    )
    last_pass = _s.latest_by(
        (r for r in all_runs if r["passed"] and str(r["run_on"]) <= cip_end.isoformat()),
        "recipe",
        "run_on",
        "code",
    )
    active = sorted(
        (r for r in recipes.values() if r["status"] == "active"), key=lambda r: str(r["code"])
    )
    recipe_rows = [_recipe_row(recipe, last_pass, cip_end) for recipe in active]
    cell, prior = pass_cell(runs), pass_cell(previous)
    cip_out: dict[str, object] = {**cell, "failed_runs": len(failed)}
    cip_out.update(previous_period=previous_period(period), previous_runs=prior["runs"])
    cip_out["previous_pass_rate_bp"] = prior["pass_rate_bp"] if previous else None
    delta = cell["pass_rate_bp"] - prior["pass_rate_bp"] if previous and runs else None
    cip_out["pass_rate_delta_bp"] = delta
    cip_out.update(by_recipe=grouped_pass_rates(runs, "recipe"), by_equipment=by_equipment)
    cip_out.update(failure_mode_counts=modes, repeat_failure_equipment=repeats)
    cip_out["failed_without_recipe"] = [
        str(r["code"]) for r in failed if str(r["recipe"]) not in recipes
    ]
    cip_out.update(equipment_streaks=streaks, active_recipes=recipe_rows)
    cip_out["never_succeeded_recipes"] = [r["recipe"] for r in recipe_rows if r["never_succeeded"]]
    cip_out["deviation"] = _deviations(runs, recipes)
    cip_out["basis"] = (
        "passed flag as recorded (validator-checked); modes recomputed by "
        "validation_failures; temperature deviation is above the recipe minimum"
    )
    return _s.period_report(period, **cip_out)


Pair = tuple[Record, Record, Record]


def _dose_cell(pairs: list[Pair]) -> dict[str, object]:
    """Dose/active/solution totals for (dose, lot, cycle) triples."""
    dosed = sum(stored_int_field(dose, "dosed_ml") for dose, _lot, _cycle in pairs)
    active = sum(
        stored_int_field(dose, "dosed_ml") * stored_int_field(lot, "concentration_bp") // 10000
        for dose, lot, _cycle in pairs
    )
    cycles = {str(dose["cip_cycle"]) for dose, _lot, _cycle in pairs}
    deviation = [
        achieved_concentration_bp(
            lot, stored_int_field(dose, "dosed_ml"), stored_int_field(dose, "solution_volume_ml")
        )
        - stored_int_field(dose, "target_concentration_bp")
        for dose, lot, _cycle in pairs
    ]
    cell: dict[str, object] = {"doses": len(pairs), "cycles": len(cycles), "dosed_ml": dosed}
    cell.update(active_chemical_ml=active, cost_cents_per_cycle=None)
    cell["mean_achieved_deviation_bp"] = mean_of(deviation)
    cell.update(
        dose_ml_per_cycle=per_of(dosed, len(cycles)),
        active_ml_per_cycle=per_of(active, len(cycles)),
    )
    return cell


def _grouped_doses(pairs: list[Pair], key: Callable[[Pair], str]) -> dict[str, dict[str, object]]:
    groups: dict[str, list[Pair]] = {}
    for pair in pairs:
        groups.setdefault(key(pair), []).append(pair)
    return {name: _dose_cell(groups[name]) for name in sorted(groups)}


def _shrinkage_row(lot_code: str, check: Record, lot: Record, dosed_ml: int) -> dict[str, object]:
    book, variance = stored_int_field(check, "book_ml"), stored_int_field(check, "variance_ml")
    row: dict[str, object] = {"lot": lot_code, "chemical": lot.get("chemical", "")}
    row.update(concentration_bp=lot.get("concentration_bp"), checked_on=check["checked_on"])
    row.update(dosed_ml_in_period=dosed_ml, book_ml=book, counted_ml=check["counted_ml"])
    row.update(
        variance_ml=variance,
        shrinkage_ml=max(0, -variance),
        shrinkage_bp=ratio_bp(-variance, book) if book and variance < 0 else 0,
    )
    return row


def _shrinkage(
    checks: list[Record], lots: dict[str, Record], dosed_by_lot: dict[str, int]
) -> tuple[list[dict[str, object]], list[str]]:
    cip_latest = _s.latest_by(checks, "lot", "checked_on", "code")
    rows = [
        _shrinkage_row(code, check, lots.get(code, {}), dosed_by_lot[code])
        for code, check in cip_latest.items()
        if code in dosed_by_lot
    ]
    ranked = sorted(rows, key=lambda r: (-int(str(r["shrinkage_bp"])), str(r["lot"])))
    return ranked, sorted(code for code in cip_latest if code not in dosed_by_lot)


def _alarms(alarms: list[Record], cycles: int) -> dict[str, object]:
    closed = [
        (cleared - raised).days
        for row in alarms
        if row["status"] == "cleared"
        and (cleared := date_of(row["cleared_on"])) is not None
        and (raised := date_of(row["raised_on"])) is not None
    ]
    by_type = _s.count_by(alarms, "alarm_type")
    cip_out: dict[str, object] = {"alarms_raised": len(alarms), "alarms_cleared": len(closed)}
    cip_out["alarms_open"] = sum(1 for r in alarms if r["status"] != "cleared")
    cip_out["mean_days_to_close"] = mean_of(closed)
    cip_out["median_days_to_close"] = _s.median_of(closed)
    cip_out["alarms_per_100_cycles_bp"] = _s.ratio_bp_or_none(len(alarms), cycles)
    cip_out["by_alarm_type"] = dict(sorted(by_type.items()))
    cip_out["repeat_alarm_types"] = _s.ranked_by(
        [
            {"alarm_type": name, "alarms": n, "share_bp": ratio_bp(n, len(alarms))}
            for name, n in by_type.items()
            if n >= 2
        ],
        "alarms",
    )
    return cip_out


def _recovery_row(equipment: str, group: list[Record]) -> dict[str, object]:
    cell = reuse_cell(group)
    rate = _s.ratio_bp_or_none(cell["reused_ml"], cell["recovered_ml"])
    return {"equipment": equipment, **cell, "recovery_bp": rate}


def chemical_efficiency_report(store: Store, period: str) -> dict[str, object]:
    """Dose intensity, active chemical, shrinkage, recovery, alarm load."""
    _cip_start, _end = period_bounds(period)
    lots = _s.records_by_code(store, "cip_chemical_lot")
    cycles = {
        str(r["code"]): r
        for r in _s.period_rows(store, "cip_cycle", "cycle_on", period, exclude_statuses=("void",))
    }
    pairs: list[Pair] = []
    excluded = 0
    for dose in store.all_records("chemical_dose"):
        cycle, lot = cycles.get(str(dose["cip_cycle"])), lots.get(str(dose["chemical_lot"]))
        if dose["status"] == "void" or cycle is None or lot is None:
            excluded += 1
        else:
            pairs.append((dose, lot, cycle))
    dosed_by_lot: dict[str, int] = {}
    for dose, _lot, _cycle in pairs:
        code = str(dose["chemical_lot"])
        dosed_by_lot[code] = dosed_by_lot.get(code, 0) + stored_int_field(dose, "dosed_ml")
    shrinkage, not_dosed = _shrinkage(
        _s.period_rows(store, "chemical_stock_check", "checked_on", period), lots, dosed_by_lot
    )
    reuse = _s.period_rows(
        store, "rinse_water_reuse", "recorded_on", period, exclude_statuses=("void",)
    )
    recovery = [
        _recovery_row(name, group)
        for name, group in sorted(_s.grouped_by(reuse, "equipment").items())
    ]
    recovered = sum(int(str(r["recovered_ml"])) for r in recovery)
    reused = sum(int(str(r["reused_ml"])) for r in recovery)
    cip_out: dict[str, object] = {"cycles_in_period": len(cycles), **_dose_cell(pairs)}
    cip_out["by_chemical"] = _grouped_doses(pairs, lambda p: str(p[1]["chemical"]))
    cip_out["by_equipment"] = _grouped_doses(pairs, lambda p: str(p[2]["equipment"]))
    cip_out["doses_excluded_void_or_outside_period"] = excluded
    cip_out.update(shrinkage_by_lot=shrinkage, checked_lots_not_dosed_in_period=not_dosed)
    cip_out["rinse_recovery_by_equipment"] = _s.ranked_by(recovery, "reused_ml")
    cip_out.update(rinse_recovered_ml=recovered, rinse_reused_ml=reused)
    cip_out["rinse_recovery_bp"] = _s.ratio_bp_or_none(reused, recovered)
    cip_out["alarms"] = _alarms(
        _s.period_rows(store, "cip_alarm", "raised_on", period), len(cycles)
    )
    cip_out["basis"] = (
        "no lot price field (cost None, ml stated); no re-measured "
        "concentration on stock checks (shrinkage is the proxy)"
    )
    return _s.period_report(period, **cip_out)
