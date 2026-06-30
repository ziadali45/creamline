"""Dairy line utilisation: packing drawdown, skim account, whey.

Packing sections are runs packed in the period; cohort sections
are the parents made in the period -- churns churned, yoghurt
cultured, separator runs run -- with their all-time recorded
drawdown as it stands, so a parent packed after the period still
shows its utilisation and the basis says so. Waste counts inside
drawdown because the packing caps count it there. Skim dispatched
in the period is a dispatch cohort, distinct from the run cohort
whose undispatched remainder is aged. Whey value is not repeated
here: the whey-value report prices animal-feed whey under its
contract, and no price exists for the other dispositions or for
skim, so those values are None. Butter packing names its line as
free text and yoghurt packing names none; neither records shift
hours or rated capacity, so line capacity utilisation is None.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, timedelta
from typing import cast

from creamline.declarations import Record
from creamline.domain_dairy_lines import filled_ml, packed_grams, split_recorded
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    codes_where,
    count_by,
    count_where,
    distinct_of,
    distribution,
    grouped_by,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sum_by,
)
from creamline.units import date_of, int_field, period_bounds

_DAIRY_UTILISATION_BASIS = {
    "packing_cohort": "runs packed in period, recorded only; voided apart",
    "parent_cohort": "parents made in period, all-time recorded drawdown as it "
    "stands (packing after the period included), waste inside drawdown",
    "skim": "dispatched section is a dispatch-date cohort; run cohort remainder "
    "is skim produced minus all-time recorded dispositions",
    "whey": "collected cohort by disposition and status as they stand; value "
    "lives in whey-value, other dispositions and skim have no price",
    "gaps_none": "line capacity utilisation (no shift hours or rated capacity), "
    "yoghurt packing line, skim value, whey value by disposition, packing labour",
}


def _cells(
    rows: list[Record],
    key: str | Callable[[Mapping[str, object]], str],
    value: Callable[[Mapping[str, object]], int],
) -> list[dict[str, object]]:
    """Volume cells by key with share of the cohort total, largest first."""
    totals, counts = sum_by(rows, key, value), count_by(rows, key)
    whole = sum(totals.values())
    dairy_cells: list[dict[str, object]] = [
        {
            "key": name,
            "rows": counts[name],
            "volume": amount,
            "share_bp": ratio_bp_or_none(amount, whole),
        }
        for name, amount in totals.items()
    ]
    return sorted(dairy_cells, key=lambda cell: (-int(str(cell["volume"])), str(cell["key"])))


def _drawdown(
    parents: list[Record],
    grouped: dict[str, list[Record]],
    amount: Callable[[Record], int],
    held_field: str,
) -> dict[str, object]:
    """All-time drawdown of a parent cohort: utilisation and remainder."""
    drawn = {
        str(parent["code"]): sum(amount(row) for row in grouped.get(str(parent["code"]), []))
        for parent in parents
    }
    dairy_held = {str(parent["code"]): int_field(parent, held_field) for parent in parents}
    remaining = {code: dairy_held[code] - drawn[code] for code in dairy_held}
    return {
        "parents": len(parents),
        "held_total": sum(dairy_held.values()),
        "drawn_total": sum(drawn.values()),
        "remaining_total": sum(remaining.values()),
        "utilisation_bp_distribution": distribution(
            ratio_bp_or_none(drawn[code], dairy_held[code]) or 0
            for code in dairy_held
            if dairy_held[code]
        ),
        "utilisation_weighted_bp": ratio_bp_or_none(sum(drawn.values()), sum(dairy_held.values())),
        "fully_drawn": sum(1 for code in dairy_held if drawn[code] and remaining[code] == 0),
        "partially_drawn": sum(1 for code in dairy_held if drawn[code] and remaining[code] > 0),
        "untouched": sorted(code for code in dairy_held if not drawn[code]),
        "remaining_distribution": distribution(value for value in remaining.values() if value > 0),
    }


def _packing(
    store: Store, entity: str, amount: Callable[[Record], int], waste: str, period: str
) -> tuple[list[Record], dict[str, object]]:
    dated = period_rows(store, entity, "packed_on", period)
    runs, voided = split_recorded(dated)
    packed = sum(amount(row) for row in runs)
    wasted = sum(int_field(row, waste) for row in runs)
    dairy_section: dict[str, object] = {
        "runs": len(runs),
        "voided": voided,
        "active_days": distinct_of(runs, "packed_on"),
        "packed_total": packed,
        "waste_total": wasted,
        "waste_bp_of_drawn": ratio_bp_or_none(wasted, packed + wasted),
    }
    return runs, dairy_section


def _butter(store: Store, period: str) -> dict[str, object]:
    runs, dairy_section = _packing(store, "butter_packing_run", packed_grams, "waste_grams", period)
    churns = [
        row
        for row in period_rows(store, "butter_churn", "churned_on", period)
        if row["status"] in ("churned", "packed")
    ]
    grouped = grouped_by(
        store.all_records("butter_packing_run", filters={"status": "recorded"}), "churn"
    )
    dairy_section.update(
        {
            "packs": sum(int_field(row, "packs") for row in runs),
            "packs_per_run": distribution(int_field(row, "packs") for row in runs),
            "by_pack_size_grams": _cells(runs, lambda r: str(r["pack_size_grams"]), packed_grams),
            "by_line": _cells(runs, lambda r: str(r.get("line") or "unstated"), packed_grams),
            "line_unstated_runs": sum(1 for row in runs if not row.get("line")),
            "churn_cohort": _drawdown(
                churns,
                grouped,
                lambda r: packed_grams(r) + int_field(r, "waste_grams"),
                "butter_grams",
            ),
        }
    )
    return dairy_section


def _yoghurt(store: Store, period: str) -> dict[str, object]:
    runs, dairy_section = _packing(store, "yoghurt_packing_run", filled_ml, "waste_ml", period)
    batches = [
        row
        for row in period_rows(store, "yoghurt_batch", "cultured_on", period)
        if row["status"] in ("set", "packed")
    ]
    grouped = grouped_by(
        store.all_records("yoghurt_packing_run", filters={"status": "recorded"}), "batch"
    )
    dairy_section.update(
        {
            "pots": sum(int_field(row, "pots") for row in runs),
            "pots_per_run": distribution(int_field(row, "pots") for row in runs),
            "by_flavour": _cells(runs, "flavour", filled_ml),
            "by_pot_ml": _cells(runs, lambda r: str(r["pot_ml"]), filled_ml),
            "batch_cohort": _drawdown(
                batches, grouped, lambda r: filled_ml(r) + int_field(r, "waste_ml"), "milk_ml"
            ),
        }
    )
    return dairy_section


def _skim(store: Store, period: str, dairy_utilisation_end: date) -> dict[str, object]:
    dated = period_rows(store, "skim_disposition", "dispatched_on", period)
    sent, voided = split_recorded(dated)
    runs_by_code = records_by_code(store, "separator_run")
    lags = [
        (
            cast(date, date_of(row["dispatched_on"]))
            - cast(date, date_of(runs_by_code[str(row["separator_run"])]["run_on"]))
        ).days
        for row in sent
        if str(row["separator_run"]) in runs_by_code
    ]
    cohort = period_rows(store, "separator_run", "run_on", period, only_statuses=("recorded",))
    grouped = grouped_by(
        store.all_records("skim_disposition", filters={"status": "recorded"}), "separator_run"
    )
    drawdown = _drawdown(cohort, grouped, lambda r: int_field(r, "volume_ml"), "skim_ml")
    open_runs = [
        row
        for row in cohort
        if int_field(row, "skim_ml")
        > sum(int_field(d, "volume_ml") for d in grouped.get(str(row["code"]), []))
    ]
    oldest = min(open_runs, key=lambda row: str(row["run_on"]), default=None)
    volume = sum(int_field(row, "volume_ml") for row in sent)
    disposal = sum(int_field(r, "volume_ml") for r in sent if r["disposition"] == "disposal")
    return {
        "dispatched_rows": len(sent),
        "voided": voided,
        "dispatched_ml": volume,
        "by_disposition": _cells(sent, "disposition", lambda r: int_field(r, "volume_ml")),
        "disposal_share_bp": ratio_bp_or_none(disposal, volume),
        "dispatch_lag_days": distribution(lags),
        "separator_runs_touched": distinct_of(sent, "separator_run"),
        "destination_missing_rows": sum(1 for row in sent if not row.get("destination")),
        "destination_missing_ml": sum(
            int_field(row, "volume_ml") for row in sent if not row.get("destination")
        ),
        "run_cohort": drawdown,
        "oldest_undispatched": (
            {
                "code": str(oldest["code"]),
                "run_on": str(oldest["run_on"]),
                "remaining_ml": int_field(oldest, "skim_ml")
                - sum(int_field(d, "volume_ml") for d in grouped.get(str(oldest["code"]), [])),
                "age_days": (dairy_utilisation_end - date_of(oldest["run_on"])).days,  # type: ignore[operator]
            }
            if oldest is not None
            else None
        ),
    }


def _whey(
    store: Store, period: str, dairy_utilisation_start: date, dairy_utilisation_end: date
) -> dict[str, object]:
    cohort = period_rows(store, "whey_batch", "collected_on", period)
    total = sum(int_field(row, "volume_ml") for row in cohort)
    by_status = sum_by(cohort, "status", "volume_ml")
    protein_stated = [row for row in cohort if row.get("protein_bp") is not None]
    contracts = store.all_records("whey_contract")
    overlapping = [
        row
        for row in contracts
        if row["status"] == "active"
        and str(row["starts_on"]) <= dairy_utilisation_end.isoformat()
        and str(row["ends_on"]) >= dairy_utilisation_start.isoformat()
    ]
    horizon = (dairy_utilisation_end + timedelta(days=30)).isoformat()
    return {
        "batches": len(cohort),
        "volume_ml": total,
        "by_disposition": _cells(cohort, "disposition", lambda r: int_field(r, "volume_ml")),
        "by_status_ml": dict(sorted(by_status.items())),
        "used_share_bp": ratio_bp_or_none(by_status.get("used", 0), total),
        "disposed_share_bp": ratio_bp_or_none(by_status.get("disposed", 0), total),
        "still_collected_ml": by_status.get("collected", 0),
        "protein_stated_volume_share_bp": ratio_bp_or_none(
            sum(int_field(row, "volume_ml") for row in protein_stated), total
        ),
        "protein_grams": sum(
            int_field(row, "volume_ml") * int_field(row, "protein_bp") for row in protein_stated
        )
        // 10000,
        "protein_missing": codes_where(cohort, lambda r: r.get("protein_bp") is None),
        "active_contracts_overlapping": len(overlapping),
        "contract_buyers": sorted({str(row["buyer"]) for row in overlapping}),
        "contract_minimum_ml_total": sum(int_field(row, "min_monthly_ml") for row in overlapping),
        "contracts_expiring_within_30d": sorted(
            str(row["code"])
            for row in overlapping
            if dairy_utilisation_end.isoformat() < str(row["ends_on"]) <= horizon
        ),
        "draft_contracts": count_where(contracts, "status", "draft"),
    }


def line_utilisation_report(store: Store, period: str) -> dict[str, object]:
    """Packing, skim, and whey utilisation for a period."""
    dairy_utilisation_start, dairy_utilisation_end = period_bounds(period)
    utilisation_sections: dict[str, object] = {
        "butter_packing": _butter(store, period),
        "yoghurt_packing": _yoghurt(store, period),
        "skim": _skim(store, period, dairy_utilisation_end),
        "whey": _whey(store, period, dairy_utilisation_start, dairy_utilisation_end),
        "line_capacity_utilisation_bp": None,
        "skim_value_cents": None,
    }
    return analytics_report(period, _DAIRY_UTILISATION_BASIS, utilisation_sections)
