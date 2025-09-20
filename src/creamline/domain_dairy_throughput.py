"""Dairy line throughput: separator, cream, churn, yoghurt cohorts.

Each section is the cohort dated in the period -- separator runs
run, cream separated, churns churned, yoghurt cultured -- with
voided and discarded rows counted apart, never in a denominator.
Fat is tracked in fat units (volume times fat basis points), so
recovery, skim loss, and fat closure need no density assumption;
closure below 10000bp leaves fat in the sludge, whose fat is not
recorded, and a run closing above it is named because its samples
cannot all be right. Utilisation is calendar utilisation only: no
entity records a run duration, a line identity for the separator,
churn, or yoghurt vat, or a rated capacity, so hourly throughput
and capacity utilisation are None rather than invented from the
volumes. Cream fat is optional, so churn recovery is judged only
where the cream states fat and the rest are named.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from creamline.declarations import Record
from creamline.domain_dairy import YOGHURT_PH_MAX_MILLI, YOGHURT_PH_MIN_MILLI, max_butter_grams
from creamline.domain_dairy_lines import fat_recovery_bp, fat_units, weighted_fat_bp
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sum_by,
)
from creamline.units import date_of, period_bounds, previous_period, ratio_bp

_BASIS = {
    "cohort": "rows dated in period; voided/discarded apart, status as it stands",
    "fat": "fat units are volume x fat bp; closure is cream+skim over input fat, "
    "shortfall in sludge (fat unrecorded), overclosed runs named",
    "utilisation": "active over calendar days; no duration, line, or rated "
    "capacity recorded, so hourly and capacity figures are None",
    "churn_recovery": "butter over fat-plus-moisture ceiling, judged only where "
    "cream states fat_bp; unjudged named",
    "yoghurt": "set rate is set+packed over concluded; incubation_minutes 0 is "
    "the unstated default, excluded and counted",
    "gaps_none": "hourly throughput, capacity utilisation, line identity, "
    "energy/labour cost per litre, skim fat on cream_batch",
}
_VOLUMES = ("input_ml", "cream_ml", "skim_ml", "sludge_ml")
_FAT = (("input_ml", "fat_in_bp"), ("cream_ml", "fat_cream_bp"), ("skim_ml", "fat_skim_bp"))


def num(row: Mapping[str, object], field: str) -> int:
    """One integer field, missing read as zero for sums."""
    return int(str(row.get(field) or 0))


def stated(rows: Iterable[Record], field: str) -> list[int]:
    """Values actually stated for an optional field, missing apart."""
    return [int(str(row[field])) for row in rows if row.get(field) is not None]


def _totals(rows: list[Record], fields: Iterable[str]) -> dict[str, int]:
    return {name: sum(num(row, name) for row in rows) for name in fields}


def _fat(rows: list[Record]) -> tuple[int, int, int]:
    sums = [sum(fat_units(row, volume, fat) for row in rows) for volume, fat in _FAT]
    return sums[0], sums[1], sums[2]


def _share(rows: list[Record], part: str, whole: str) -> int | None:
    totals = _totals(rows, (part, whole))
    return ratio_bp_or_none(totals[part], totals[whole])


def _aged(rows: list[Record], field: str, end: object) -> list[dict[str, object]]:
    """Codes with whole-day age at period end, oldest first."""
    aged = [
        {"code": str(row["code"]), "age_days": (end - date_of(row[field])).days}  # type: ignore[operator]
        for row in rows
    ]
    return sorted(aged, key=lambda row: -int(str(row["age_days"])))


def _separator(store: Store, period: str) -> dict[str, object]:
    dated = period_rows(store, "separator_run", "run_on", period)
    runs = [row for row in dated if row["status"] == "recorded"]
    start, end = period_bounds(period)
    calendar = (end - start).days + 1
    active = {str(row["run_on"]) for row in runs}
    daily = sum_by(runs, "run_on", "input_ml")
    totals, (fat_in, fat_cream, fat_skim) = _totals(runs, _VOLUMES), _fat(runs)
    recoveries = {str(row["code"]): fat_recovery_bp(row) for row in runs}
    judged = [value for value in recoveries.values() if value is not None]
    previous = period_rows(
        store, "separator_run", "run_on", previous_period(period), only_statuses=("recorded",)
    )
    prev_in, prev_cream, _ = _fat(previous)
    prev_input = sum(num(row, "input_ml") for row in previous)
    recovery, prev_recovery = (
        ratio_bp_or_none(fat_cream, fat_in),
        ratio_bp_or_none(prev_cream, prev_in),
    )
    by_silo = []
    for silo, rows in sorted(grouped_by(runs, "silo").items()):
        silo_in, silo_cream, _ = _fat(rows)
        by_silo.append(
            {
                "silo": silo,
                "runs": len(rows),
                "active_days": len({str(row["run_on"]) for row in rows}),
                "input_ml": sum(num(row, "input_ml") for row in rows),
                "cream_share_bp": _share(rows, "cream_ml", "input_ml"),
                "fat_recovery_bp": ratio_bp_or_none(silo_cream, silo_in),
                "sludge_share_bp": _share(rows, "sludge_ml", "input_ml"),
            }
        )
    overclosed = [
        str(row["code"])
        for row in runs
        if fat_units(row, "cream_ml", "fat_cream_bp") + fat_units(row, "skim_ml", "fat_skim_bp")
        > fat_units(row, "input_ml", "fat_in_bp")
    ]
    return {
        "runs": len(runs),
        "voided": len(dated) - len(runs),
        "calendar_days": calendar,
        "active_days": len(active),
        "active_day_share_bp": ratio_bp(len(active), calendar),
        "runs_per_active_day_x100": len(runs) * 100 // len(active) if active else None,
        **totals,
        "input_per_active_day_ml": totals["input_ml"] // len(active) if active else None,
        "daily_input_ml": distribution(daily.values()),
        "cream_share_bp": ratio_bp_or_none(totals["cream_ml"], totals["input_ml"]),
        "skim_share_bp": ratio_bp_or_none(totals["skim_ml"], totals["input_ml"]),
        "sludge_share_bp": ratio_bp_or_none(totals["sludge_ml"], totals["input_ml"]),
        "input_fat_bp": weighted_fat_bp(fat_in, totals["input_ml"]),
        "cream_fat_bp": weighted_fat_bp(fat_cream, totals["cream_ml"]),
        "skim_fat_bp": weighted_fat_bp(fat_skim, totals["skim_ml"]),
        "fat_recovery_bp": recovery,
        "skim_fat_loss_bp": ratio_bp_or_none(fat_skim, fat_in),
        "fat_closure_bp": ratio_bp_or_none(fat_cream + fat_skim, fat_in),
        "unaccounted_fat_units": fat_in - fat_cream - fat_skim,
        "fat_overclosed_runs": sorted(overclosed),
        "recovery_bp_distribution": distribution(judged),
        "zero_fat_runs": len(runs) - len(judged),
        "recovery_below_9000bp": sorted(
            code for code, value in recoveries.items() if value is not None and value < 9000
        ),
        "concentration_bp": distribution(
            ratio_bp(num(r, "fat_cream_bp"), num(r, "fat_in_bp"))
            for r in runs
            if num(r, "fat_in_bp")
        ),
        "by_silo": by_silo,
        "previous_period": {
            "period": previous_period(period),
            "runs": len(previous),
            "input_ml": prev_input,
            "input_delta_bp": ratio_bp_or_none(totals["input_ml"] - prev_input, prev_input),
            "fat_recovery_bp": prev_recovery,
            "recovery_delta_bp": (
                recovery - prev_recovery
                if recovery is not None and prev_recovery is not None
                else None
            ),
        },
    }


def _cream(store: Store, period: str) -> dict[str, object]:
    cohort = period_rows(store, "cream_batch", "separated_on", period)
    _start, end = period_bounds(period)
    churns = grouped_by(store.all_records("butter_churn"), "cream_batch")
    lags, before = [], []
    for batch in cohort:
        for churn in churns.get(str(batch["code"]), []):
            lag = (date_of(churn["churned_on"]) - date_of(batch["separated_on"])).days  # type: ignore[operator]
            lags.append(lag)
            if lag < 0:
                before.append(str(churn["code"]))
    register = [
        row
        for row in store.all_records("cream_batch")
        if row["status"] == "separated" and str(row["separated_on"]) <= end.isoformat()
    ]
    totals = _totals(cohort, ("input_ml", "cream_ml", "skim_ml"))
    fat_stated = sum(num(r, "cream_ml") for r in cohort if r.get("fat_bp") is not None)
    statuses = count_by(cohort, "status")
    return {
        "batches": len(cohort),
        "by_status": dict(sorted(statuses.items())),
        **totals,
        "cream_share_bp": ratio_bp_or_none(totals["cream_ml"], totals["input_ml"]),
        "fat_bp_distribution": distribution(stated(cohort, "fat_bp")),
        "fat_missing": sorted(str(r["code"]) for r in cohort if r.get("fat_bp") is None),
        "fat_stated_cream_share_bp": ratio_bp_or_none(fat_stated, totals["cream_ml"]),
        "churned_share_bp": ratio_bp_or_none(statuses.get("churned", 0), len(cohort)),
        "discarded_share_bp": ratio_bp_or_none(statuses.get("discarded", 0), len(cohort)),
        "separated_to_churned_days": distribution(lags),
        "same_day_churns": sum(1 for lag in lags if lag == 0),
        "churned_before_separated": sorted(before),
        "still_separated_register": len(register),
        "oldest_still_separated": _aged(register, "separated_on", end)[:5],
    }


def _churn(store: Store, period: str) -> dict[str, object]:
    cohort = period_rows(store, "butter_churn", "churned_on", period)
    live = [row for row in cohort if row["status"] != "discarded"]
    creams = records_by_code(store, "cream_batch")
    judged, unjudged = [], []
    for churn in live:
        cream = creams.get(str(churn["cream_batch"]))
        if cream is None or cream.get("fat_bp") is None or max_butter_grams(cream) == 0:
            unjudged.append(str(churn["code"]))
        else:
            judged.append((churn, cream))
    butter = sum(num(row, "butter_grams") for row in live)
    buttermilk = sum(num(row, "buttermilk_ml") for row in live)
    judged_butter = sum(num(churn, "butter_grams") for churn, _ in judged)
    cream_ml = sum(num(cream, "cream_ml") for _, cream in judged)
    return {
        "churns": len(live),
        "discarded": len(cohort) - len(live),
        "discarded_butter_grams": sum(
            num(r, "butter_grams") for r in cohort if r["status"] == "discarded"
        ),
        "by_status": dict(sorted(count_by(live, "status").items())),
        "butter_grams": butter,
        "buttermilk_ml": buttermilk,
        "buttermilk_ml_per_kg_butter": buttermilk * 1000 // butter if butter else None,
        "salt_bp_distribution": distribution(num(row, "salt_bp") for row in live),
        "salted_share_bp": ratio_bp_or_none(
            sum(1 for row in live if num(row, "salt_bp") > 0), len(live)
        ),
        "recovery_bp_distribution": distribution(
            ratio_bp(num(churn, "butter_grams"), max_butter_grams(cream)) for churn, cream in judged
        ),
        "recovery_weighted_bp": ratio_bp_or_none(
            judged_butter, sum(max_butter_grams(cream) for _, cream in judged)
        ),
        "butter_grams_per_1000l_cream": (
            judged_butter * 1_000_000 // cream_ml if cream_ml else None
        ),
        "unjudged": sorted(unjudged),
    }


def _yoghurt(store: Store, period: str) -> dict[str, object]:
    cohort = period_rows(store, "yoghurt_batch", "cultured_on", period)
    _start, end = period_bounds(period)
    statuses = count_by(cohort, "status")
    concluded = sum(statuses.get(name, 0) for name in ("set", "packed", "discarded"))
    ph = stated(cohort, "final_ph_milli")
    minutes = [num(r, "incubation_minutes") for r in cohort if num(r, "incubation_minutes")]
    in_band = sum(1 for v in ph if YOGHURT_PH_MIN_MILLI <= v <= YOGHURT_PH_MAX_MILLI)
    return {
        "batches": len(cohort),
        "by_status": dict(sorted(statuses.items())),
        "milk_ml": sum(num(row, "milk_ml") for row in cohort),
        "set_rate_bp": ratio_bp_or_none(
            statuses.get("set", 0) + statuses.get("packed", 0), concluded
        ),
        "discarded_share_bp": ratio_bp_or_none(statuses.get("discarded", 0), len(cohort)),
        "incubating": _aged([r for r in cohort if r["status"] == "incubating"], "cultured_on", end),
        "final_ph_milli_distribution": distribution(ph),
        "ph_in_band_bp": ratio_bp_or_none(in_band, len(ph)),
        "ph_below_band": sum(1 for v in ph if v < YOGHURT_PH_MIN_MILLI),
        "ph_above_band": sum(1 for v in ph if v > YOGHURT_PH_MAX_MILLI),
        "ph_missing": sorted(str(r["code"]) for r in cohort if r.get("final_ph_milli") is None),
        "incubation_minutes_distribution": distribution(minutes),
        "incubation_minutes_unstated": len(cohort) - len(minutes),
        "incubation_mdeg_distribution": distribution(stated(cohort, "incubation_mdeg")),
        "incubation_mdeg_missing": sum(1 for r in cohort if r.get("incubation_mdeg") is None),
        "culture_coverage_bp": ratio_bp_or_none(
            sum(1 for r in cohort if r.get("culture")), len(cohort)
        ),
        "without_culture": sorted(str(r["code"]) for r in cohort if not r.get("culture")),
        "milk_by_culture_ml": dict(
            sorted(sum_by(cohort, lambda r: str(r.get("culture") or "unstated"), "milk_ml").items())
        ),
    }


def line_throughput_report(store: Store, period: str) -> dict[str, object]:
    """Separator, cream, churn, and yoghurt throughput for a period."""
    return period_report(
        period,
        separator=_separator(store, period),
        cream=_cream(store, period),
        churn=_churn(store, period),
        yoghurt=_yoghurt(store, period),
        hourly_throughput_ml=None,
        capacity_utilisation_bp=None,
        basis=_BASIS,
    )
