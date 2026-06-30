"""Brine management analytics: tank life, test cadence, corrections.

Moulding yield states the run cohort's brine coverage and period test
band share; this is the tank register behind it. Concentration now is
the latest recorded test by period end, else declared strength with
the source named, so a never-tested tank is never read as measured.
Reuse reconciliation compares ``reuse_count`` with non-void
immersions: creation consumes a reuse and voiding does not return
it, so voids explain a positive delta only up to their count and the
rest is named unexplained. Corrections pair a period action test
with the next same-tank test by period end, judged on distance to
the 2000 bp target, so watering an over-strong tank can succeed.
Episodes are consecutive out-of-band tests; recovery runs to the
next in-band test and an open episode is named unrecovered. The
forecast divides reuses remaining by period immersions; no period
immersions means no rate and ``None`` life, not infinite. Gaps as
``None``: no microbial count, salt price, status-change date (so no
turnover timing), or immersion clock (so no actual hours) is recorded.
"""

from __future__ import annotations

from itertools import pairwise

from creamline.declarations import Record
from creamline.domain_moulding import BRINE_TARGET_BP, in_brine_band, reuses_remaining
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    codes_where,
    count_by,
    count_where,
    distribution,
    grouped_by,
    in_period,
    ordered_by,
    ratio_bp_or_none,
    sorted_counts,
    total_of,
)
from creamline.units import (
    date_of,
    delta_bp,
    per_of,
    period_bounds,
    previous_period,
    stored_int_field,
)

_BRINE_BASIS = {
    "concentration_now": "latest recorded test by period end, else declared strength",
    "reuse_delta": "reuse_count minus non-void immersions; voids explain at most their count",
    "correction": "period action test paired with next same-tank test by period end",
    "forecast_and_gaps": "reuses over period immersions; microbial/salt-cost/turnover/hours None",
}
_ACTIONS = ("salt_added", "water_added", "replaced")


def _conc(row: Record) -> int:
    return stored_int_field(row, "concentration_bp")


def _reuse_bp(row: Record) -> int:
    return (
        ratio_bp_or_none(stored_int_field(row, "reuse_count"), stored_int_field(row, "max_reuses"))
        or 0
    )


def _corrections(
    by_tank: dict[str, list[Record]], tanks: dict[str, Record], period: str
) -> dict[str, object]:
    acted: dict[str, list[tuple[Record, Record | None]]] = {a: [] for a in _ACTIONS}
    for sequence in by_tank.values():
        for index, row in enumerate(sequence):
            if row["action"] in acted and str(row["tested_on"]).startswith(period):
                acted[str(row["action"])].append(
                    (row, sequence[index + 1] if index + 1 < len(sequence) else None)
                )
    brine_cells: dict[str, dict[str, object]] = {}
    per_bp_gained: list[int] = []
    for action, pairs in acted.items():
        followed = [(row, nxt) for row, nxt in pairs if nxt is not None]
        deltas = [_conc(nxt) - _conc(row) for row, nxt in followed]
        toward = sum(
            abs(_conc(nxt) - BRINE_TARGET_BP) < abs(_conc(row) - BRINE_TARGET_BP)
            for row, nxt in followed
        )
        per_bp_gained += [
            stored_int_field(row, "salt_added_grams") // delta
            for (row, _nxt), delta in zip(followed, deltas, strict=True)
            if action == "salt_added" and delta > 0
        ]
        brine_cells[action] = {
            "corrections": len(pairs), "with_follow_up": len(followed),
            "delta_bp": distribution(deltas), "toward_target": toward,
            "toward_target_bp": ratio_bp_or_none(toward, len(followed)),
            "salt_added_grams": total_of([row for row, _nxt in pairs], "salt_added_grams"),
            "salt_grams_per_1000l": distribution(
                stored_int_field(row, "salt_added_grams")
                * 1_000_000
                // stored_int_field(tanks[str(row["brine"])], "volume_ml")
                for row, _nxt in pairs
                if stored_int_field(tanks[str(row["brine"])], "volume_ml")
            )}  # fmt: skip
    return {
        "by_action": brine_cells,
        "salt_grams_per_bp_gained": distribution(per_bp_gained),
        "without_follow_up_by_period_end": sorted(
            str(row["code"]) for pairs in acted.values() for row, nxt in pairs if nxt is None
        ),
    }


def _forecast_row(tank: Record, period_by_tank: dict[str, int]) -> dict[str, object]:
    rate = period_by_tank.get(str(tank["code"]), 0)
    remaining = reuses_remaining(tank)
    return {"brine": str(tank["code"]), "reuses_remaining": remaining, "period_immersions": rate,
            "periods_of_life_x100": per_of(remaining, rate, 100)}  # fmt: skip


def _stated(rows: list[Record], field: str) -> tuple[dict[str, object], int | None]:
    stated = [stored_int_field(row, field) for row in rows if row[field] is not None]
    return distribution(stated), ratio_bp_or_none(len(rows) - len(stated), len(rows))


def _episodes(by_tank: dict[str, list[Record]]) -> dict[str, object]:
    episodes, longest, recovery, unrecovered, ever_out = 0, 0, [], [], []
    out_tests = total_tests = 0
    for code, rows in sorted(by_tank.items()):
        run_start, run_length = None, 0
        for row in rows:
            total_tests += 1
            if in_brine_band(_conc(row)):
                if run_start is not None:
                    brine_start, back = date_of(run_start), date_of(row["tested_on"])
                    if brine_start and back:
                        recovery.append((back - brine_start).days)
                run_start, run_length = None, 0
            else:
                out_tests += 1
                if run_start is None:
                    episodes += 1
                    run_start = str(row["tested_on"])
                    if code not in ever_out:
                        ever_out.append(code)
                run_length += 1
                longest = max(longest, run_length)
        if run_start is not None:
            unrecovered.append(code)
    return {
        "episodes": episodes, "longest_episode_tests": longest,
        "recovery_days": distribution(recovery), "unrecovered_tanks": unrecovered,
        "tanks_ever_out_of_band": ever_out,
        "out_of_band_tests_bp_all_time": ratio_bp_or_none(out_tests, total_tests)}  # fmt: skip


def brine_management_report(store: Store, period: str) -> dict[str, object]:
    """Tank life and reuse, test cadence, corrections, episodes, forecast."""
    _brine_start, brine_end = period_bounds(period)
    tanks = store.all_records("brine_batch")
    brine_by_code = {str(row["code"]): row for row in tanks}
    active = [row for row in tanks if row["status"] == "active"]
    tests = ordered_by(
        (
            r
            for r in store.all_records("brine_test")
            if r["status"] == "recorded" and str(r["tested_on"]) <= brine_end.isoformat()
        ),
        "tested_on",
    )
    by_tank = grouped_by(tests, "brine")
    immersions = store.all_records("brine_immersion")
    live = [row for row in immersions if row["status"] != "void"]
    period_live = in_period(live, "immersed_on", period)
    brine_latest = {code: rows[-1] for code, rows in by_tank.items()}

    def concentration(tank: Record) -> int:
        test = brine_latest.get(str(tank["code"]))
        return _conc(test) if test else _conc(tank)

    active_volume = total_of(active, "volume_ml")
    gaps = [
        (b_day - a_day).days
        for rows in by_tank.values()
        for a, b in pairwise(rows)
        if (a_day := date_of(a["tested_on"])) is not None
        and (b_day := date_of(b["tested_on"])) is not None
    ]
    untested = {
        str(r["code"]): (brine_end - day).days
        for r in active
        if str(r["code"]) in brine_latest
        and (day := date_of(brine_latest[str(r["code"])]["tested_on"])) is not None
        and (brine_end - day).days > 30
    }
    period_tests = in_period(tests, "tested_on", period)
    live_by_tank = count_by(live, "brine")
    void_by_tank = count_by([r for r in immersions if r["status"] == "void"], "brine")
    unexplained = {
        str(tank["code"]): delta - void_by_tank.get(str(tank["code"]), 0)
        for tank in tanks
        for delta in [
            stored_int_field(tank, "reuse_count") - live_by_tank.get(str(tank["code"]), 0)
        ]
        if delta - void_by_tank.get(str(tank["code"]), 0) != 0
    }
    period_by_tank = count_by(period_live, "brine")
    forecast = [_forecast_row(tank, period_by_tank) for tank in ordered_by(active, "code")]
    end_text = brine_end.isoformat()
    still = [r for r in live if r["status"] == "immersed" and str(r["immersed_on"]) <= end_text]
    weighted = (
        sum(concentration(r) * stored_int_field(r, "volume_ml") for r in active) // active_volume
        if active_volume
        else None
    )
    in_band_volume = total_of([r for r in active if in_brine_band(concentration(r))], "volume_ml")
    ph, ph_missing = _stated(period_tests, "ph_centi")
    temperature, temperature_missing = _stated(period_tests, "temperature_mdeg")
    dated = in_period(immersions, "immersed_on", period)
    void_bp = ratio_bp_or_none(count_where(dated, "status", "void"), len(dated))
    ages = distribution(
        (brine_end - d).days for r in active if (d := date_of(r["made_on"])) is not None
    )
    utilisation = distribution(_reuse_bp(r) for r in active)
    still_ages = distribution(
        (brine_end - d).days for r in still if (d := date_of(r["immersed_on"])) is not None
    )
    wheels = per_of(total_of(period_live, "wheel_count"), active_volume, 100_000_000)
    wheel_counts = distribution(stored_int_field(r, "wheel_count") for r in period_live)
    wheel_hours = per_of(
        sum(
            stored_int_field(r, "wheel_count") * stored_int_field(r, "planned_hours")
            for r in period_live
        ),
        active_volume,
        100_000_000,
    )
    repeat_runs = {run: n for run, n in sorted(count_by(period_live, "run").items()) if n >= 2}
    previous = previous_period(period)
    before_tests = [r for r in tests if str(r["tested_on"]).startswith(previous)]
    before_live = [r for r in live if str(r["immersed_on"]).startswith(previous)]
    salt_now = total_of(period_tests, "salt_added_grams")
    salt_before = total_of(before_tests, "salt_added_grams")
    testing = {
        "gap_days_between_tests": distribution(gaps), "ph_centi_in_period": ph,
        "ph_missing_bp_in_period": ph_missing, "temperature_mdeg_in_period": temperature,
        "temperature_missing_bp_in_period": temperature_missing,
        "corrections": _corrections(by_tank, brine_by_code, period), "episodes": _episodes(by_tank),
    }  # fmt: skip
    previous_section = {
        "period": previous, "recorded_tests": len(before_tests),
        "tests_delta": len(period_tests) - len(before_tests), "immersions": len(before_live),
        "immersions_delta": len(period_live) - len(before_live),
        "salt_added_grams": salt_before, "salt_added_delta_bp": delta_bp(salt_now, salt_before),
    }  # fmt: skip
    brine_sections: dict[str, object] = {
        "tanks": {
            "by_status": sorted_counts(tanks, "status"),
            "active_volume_ml": active_volume,
            "volume_weighted_concentration_bp": weighted,
            "in_band_active_volume_bp": ratio_bp_or_none(in_band_volume, active_volume),
            "active_tested": sum(1 for r in active if str(r["code"]) in brine_latest),
            "active_age_days_at_period_end": ages,
            "reuse_utilisation_bp": utilisation,
            "near_reuse_limit_8000bp": codes_where(active, lambda r: _reuse_bp(r) >= 8000),
            "exhausted_but_active": codes_where(active, lambda r: reuses_remaining(r) <= 0),
            "never_tested_active": codes_where(
                active, lambda r: str(r["code"]) not in brine_latest
            ),
            "untested_over_30d_at_period_end": dict(sorted(untested.items())),
            "unexplained_reuse_delta": dict(sorted(unexplained.items())),
        },
        "testing": testing,
        "load": {
            "wheels_per_1000l_active_volume_x100": wheels,
            "planned_wheel_hours_per_1000l_x100": wheel_hours,
            "immersion_wheel_count": wheel_counts,
            "void_bp_of_dated_immersions": void_bp,
            "repeat_runs_in_period": repeat_runs,
            "still_immersed_at_period_end": len(still),
            "still_immersed_wheels": total_of(still, "wheel_count"),
            "still_immersed_age_days": still_ages,
            "forecast": forecast,
            "exhausted_within_next_period_at_period_rate": sorted(
                str(r["brine"])
                for r in forecast
                if 0 < int(str(r["period_immersions"])) >= int(str(r["reuses_remaining"]))
            ),
            "active_without_period_immersions": sorted(
                str(row["brine"]) for row in forecast if row["period_immersions"] == 0
            ),
        },
        "previous_period": previous_section,
        "microbial_load_cfu": None,
        "salt_cost_cents": None,
        "tank_turnover_timing": None,
        "actual_immersion_hours": None,
    }
    return analytics_report(period, _BRINE_BASIS, brine_sections)
