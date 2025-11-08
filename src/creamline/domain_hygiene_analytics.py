"""Hygiene verification analytics for one period.

The registers list failing swabs and unverified changeovers in a
recent window and the latest pest visit per area; this is the
period computation behind them. Swab pass reads the flag the
validator ties to reading against limit, margin in basis points
so a pass at 99% of limit is not read like one at 10%.
Changeover verification stands as recorded, unverified work aged
to the period end, self-verification cross-checked (the
transition refuses it, so any such row arrived another way). A
pest area whose latest visit by the period end scheduled the
next round before that end lapsed inside the period. Gaps as
``None``: operator, duration, downtime, species, treatment.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import (
    codes_where,
    distribution,
    grouped_by,
    in_period,
    period_report,
    period_rows,
    pick,
    ratio_bp_or_none,
    records_by_code,
    sorted_counts,
    sum_by,
)
from creamline.units import date_of, delta_bp, period_bounds, previous_period

_BASIS = {
    "swabs": "swabbed in period, void beside; pass flag tied to limit by validator",
    "changeovers": "cleaned in period, verification as stands; unverified aged to end",
    "pest": "visited in period; lapsed is latest next due passed by period end",
    "gaps": "operator, cleaning duration, downtime, species, treatment None",
}
_ALLERGENS = ("milk", "egg", "soy", "nut", "gluten", "sesame")
_METHODS = ("wet_clean", "dry_clean", "flush", "full_cip")
_NEAR_LIMIT_BP, _UNVERIFIED_STALE_DAYS = 8000, 7
_GAPS = dict.fromkeys(
    ("swab_operator", "cleaning_duration_minutes", "changeover_downtime_minutes",
     "pest_species", "treatment_applied"))  # fmt: skip


def _int(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _margin_bp(row: Record) -> int:
    """Reading as basis points of its limit; the limit is at least 1."""
    return ratio_bp_or_none(_int(row, "rlu"), _int(row, "limit_rlu")) or 0


def _age_days(end: date, row: Record, field: str) -> int | None:
    return (end - day).days if (day := date_of(row.get(field))) is not None else None


def _delta(current: int | None, previous: int | None) -> int | None:
    return None if current is None or previous is None else delta_bp(current, previous)


def _top(counts: dict[str, int], whole: int, unit: str) -> dict[str, object] | None:
    if not counts:
        return None
    name, value = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[0]
    return {"name": name, unit: value, "share_bp": ratio_bp_or_none(value, whole)}


def _swab_cell(group: list[Record]) -> dict[str, object]:
    passed = sum(1 for row in group if row["passed"])
    return {
        "swabs": len(group), "passed": passed, "failures": len(group) - passed,
        "pass_bp": ratio_bp_or_none(passed, len(group)),
        "max_rlu": max(_int(row, "rlu") for row in group),
        "repeat_failure": len(group) - passed >= 2,
    }  # fmt: skip


Cell = Callable[[list[Record]], dict[str, object]]


def _cells(groups: dict[str, list[Record]], cell: Cell) -> dict[str, dict[str, object]]:
    return {name: cell(groups[name]) for name in sorted(groups)}


def _swab_figures(store: Store, period: str) -> dict[str, object]:
    dated = period_rows(store, "atp_swab", "swabbed_on", period)
    live = [row for row in dated if row["status"] != "void"]
    passed = [row for row in live if row["passed"]]
    failures = [row for row in live if not row["passed"]]
    by_equipment, by_surface = grouped_by(live, "equipment"), grouped_by(live, "surface")
    cells = _cells(by_equipment, _swab_cell)
    days = sorted({str(row["swabbed_on"]) for row in live})
    gaps = [(date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in pairwise(days)]
    previous = [
        row for row in in_period(store.all_records("atp_swab"), "swabbed_on",
                                 previous_period(period))
        if row["status"] != "void"
    ]  # fmt: skip
    previous_pass = ratio_bp_or_none(sum(1 for r in previous if r["passed"]), len(previous))
    pass_bp = ratio_bp_or_none(len(passed), len(live))
    figures: dict[str, object] = {
        "count": len(live), "void": len(dated) - len(live), "passed": len(passed),
        "pass_bp": pass_bp,
        "by_equipment": sorted_counts(live, "equipment"),
        "by_surface": sorted_counts(live, "surface"),
        "equipment_cells": cells,
        "surface_cells": _cells(by_surface, _swab_cell),
        "repeat_failure_equipment": sorted(
            name for name, cell in cells.items() if cell["repeat_failure"]
        ),
        "repeat_failure_surfaces": sorted(
            name for name, group in by_surface.items()
            if sum(1 for row in group if not row["passed"]) >= 2
        ),
        "rlu": distribution(_int(row, "rlu") for row in live),
        "margin_to_limit_bp": distribution(_margin_bp(row) for row in live),
        "near_limit_passes": codes_where(passed, lambda r: _margin_bp(r) >= _NEAR_LIMIT_BP),
        "failures": [
            {**pick(row, "code", "equipment", "surface", "swabbed_on", "rlu", "limit_rlu"),
             "margin_bp": _margin_bp(row)}
            for row in sorted(failures, key=lambda row: -_margin_bp(row))
        ],
        "failures_without_action": codes_where(
            failures, lambda row: not str(row.get("corrective_action") or "").strip()
        ),
        "equipment_without_swabs": sorted(
            set(records_by_code(store, "equipment")) - set(by_equipment)
        ),
        "swab_days": len(days), "gap_days": distribution(gaps),
        "previous_count": len(previous),
        "previous_pass_bp": previous_pass,
        "pass_bp_delta_bp": _delta(pass_bp, previous_pass),
    }  # fmt: skip
    return figures


def _changeover_cell(group: list[Record]) -> dict[str, object]:
    verified = sum(1 for row in group if row["status"] == "verified")
    return {
        "changeovers": len(group), "verified": verified,
        "unverified": len(group) - verified,
        "verification_bp": ratio_bp_or_none(verified, len(group)),
    }  # fmt: skip


def _changeover_figures(store: Store, period: str, end: date) -> dict[str, object]:
    dated = period_rows(store, "allergen_changeover", "cleaned_on", period)
    live = [row for row in dated if row["status"] != "void"]
    verified = [row for row in live if row["status"] == "verified"]
    unverified = [row for row in live if row["status"] == "recorded"]
    pairs = sorted_counts(live, lambda row: f"{row['from_product']}->{row['to_product']}")
    verifiers = sorted_counts(verified, "verified_by", missing="unstated")
    by_allergen, by_method = sorted_counts(live, "allergen"), sorted_counts(live, "method")
    ages = [age for row in unverified if (age := _age_days(end, row, "cleaned_on")) is not None]
    previous = [
        row for row in in_period(store.all_records("allergen_changeover"), "cleaned_on",
                                 previous_period(period))
        if row["status"] != "void"
    ]  # fmt: skip
    previous_bp = ratio_bp_or_none(
        sum(1 for row in previous if row["status"] == "verified"), len(previous)
    )
    verification_bp = ratio_bp_or_none(len(verified), len(live))
    figures: dict[str, object] = {
        "count": len(live), "void": len(dated) - len(live), "verified": len(verified),
        "verification_bp": verification_bp,
        "by_allergen": by_allergen, "by_method": by_method,
        "by_equipment": sorted_counts(live, "equipment"),
        "equipment_cells": _cells(grouped_by(live, "equipment"), _changeover_cell),
        "allergen_cells": _cells(grouped_by(live, "allergen"), _changeover_cell),
        "allergens_not_seen": [name for name in _ALLERGENS if name not in by_allergen],
        "methods_not_seen": [name for name in _METHODS if name not in by_method],
        "unverified": [
            {**pick(row, "code", "equipment", "allergen", "cleaned_on"),
             "age_days": _age_days(end, row, "cleaned_on")}
            for row in sorted(unverified, key=lambda row: str(row["cleaned_on"]))
        ],
        "unverified_age_days": distribution(ages),
        "unverified_over_stale": sum(1 for age in ages if age > _UNVERIFIED_STALE_DAYS),
        "verifiers": verifiers,
        "top_verifier": _top(verifiers, len(verified), "verified"),
        "verified_without_verifier": codes_where(
            verified, lambda row: not str(row.get("verified_by") or "").strip()
        ),
        "self_verified": codes_where(
            verified, lambda row: str(row.get("verified_by") or "") == str(row["created_by"])
        ),
        "repeat_pairs": {pair: n for pair, n in pairs.items() if n >= 2},
        "previous_count": len(previous),
        "previous_verification_bp": previous_bp,
        "verification_bp_delta_bp": _delta(verification_bp, previous_bp),
    }  # fmt: skip
    return figures


def _pest_cell(group: list[Record]) -> dict[str, object]:
    checked = sum(_int(row, "bait_stations_checked") for row in group)
    installed = sum(_int(row, "bait_stations_total") for row in group)
    latest = max(group, key=lambda row: str(row["visited_on"]))
    return {
        "visits": len(group), "findings": sum(_int(row, "findings") for row in group),
        "stations_checked": checked, "stations_installed": installed,
        "coverage_bp": ratio_bp_or_none(checked, installed),
        "last_visited_on": latest["visited_on"], "next_due_on": latest["next_due_on"],
    }  # fmt: skip


def _pest_figures(store: Store, period: str, end: date) -> dict[str, object]:
    dated = period_rows(store, "pest_control_visit", "visited_on", period)
    live = [row for row in dated if row["status"] != "void"]
    every = [row for row in store.all_records("pest_control_visit") if row["status"] != "void"]
    coverage = [
        bp for row in live
        if (bp := ratio_bp_or_none(_int(row, "bait_stations_checked"),
                                   _int(row, "bait_stations_total"))) is not None
    ]  # fmt: skip
    checked = sum(_int(row, "bait_stations_checked") for row in live)
    installed = sum(_int(row, "bait_stations_total") for row in live)
    findings = sum(_int(row, "findings") for row in live)
    intervals = [(due - visited).days for row in live
                 if (visited := date_of(row["visited_on"]))
                 and (due := date_of(row["next_due_on"]))]  # fmt: skip
    latest: dict[str, str] = {}
    for row in every:
        if str(row["visited_on"]) <= end.isoformat():
            area = str(row["area"])
            latest[area] = max(latest.get(area, ""), str(row["visited_on"]))
    lapsed = [row for row in live if str(row["next_due_on"]) <= end.isoformat()
              and latest.get(str(row["area"])) == str(row["visited_on"])]  # fmt: skip
    previous = in_period(every, "visited_on", previous_period(period))
    previous_findings = sum(_int(row, "findings") for row in previous)
    previous_coverage = ratio_bp_or_none(
        sum(_int(row, "bait_stations_checked") for row in previous),
        sum(_int(row, "bait_stations_total") for row in previous),
    )
    coverage_bp = ratio_bp_or_none(checked, installed)
    providers = sorted_counts(live, "provider", missing="unstated")
    figures: dict[str, object] = {
        "count": len(live), "void": len(dated) - len(live),
        "by_area": sorted_counts(live, "area"), "by_provider": providers,
        "area_cells": _cells(grouped_by(live, "area"), _pest_cell),
        "findings_by_area": dict(sorted(sum_by(live, "area", "findings").items())),
        "findings_by_provider": dict(sorted(
            sum_by(live, lambda r: str(r.get("provider") or "unstated"), "findings").items()
        )),
        "top_provider": _top(providers, len(live), "visits"),
        "stations_installed": installed, "stations_checked": checked,
        "stations_unchecked": installed - checked,
        "coverage_bp": coverage_bp,
        "visit_coverage_bp": distribution(coverage),
        "full_coverage_visits": sum(
            1 for row in live
            if _int(row, "bait_stations_checked") == _int(row, "bait_stations_total")
        ),
        "partial_coverage": codes_where(
            live, lambda r: _int(r, "bait_stations_checked") < _int(r, "bait_stations_total")
        ),
        "findings": findings,
        "findings_per_visit": distribution(_int(row, "findings") for row in live),
        "visits_with_findings": sum(1 for row in live if _int(row, "findings")),
        "findings_per_100_checked": findings * 100 // checked if checked else None,
        "interval_days": distribution(intervals),
        "lapsed_in_period": [
            {**pick(row, "code", "area", "visited_on", "next_due_on"),
             "days_lapsed": _age_days(end, row, "next_due_on")}
            for row in sorted(lapsed, key=lambda row: str(row["next_due_on"]))
        ],
        "areas_without_visit": sorted(
            {str(row["area"]) for row in every if str(row["visited_on"]) <= end.isoformat()}
            - {str(row["area"]) for row in live}
        ),
        "previous_count": len(previous), "previous_findings": previous_findings,
        "findings_delta": findings - previous_findings,
        "previous_coverage_bp": previous_coverage,
        "coverage_bp_delta_bp": _delta(coverage_bp, previous_coverage),
    }  # fmt: skip
    return figures


def hygiene_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Period hygiene verification: swabs, changeovers, pest visits."""
    _start, end = period_bounds(period)
    return period_report(
        period,
        basis=_BASIS,
        swabs=_swab_figures(store, period),
        changeovers=_changeover_figures(store, period, end),
        pest=_pest_figures(store, period, end),
        gaps=_GAPS,
    )
