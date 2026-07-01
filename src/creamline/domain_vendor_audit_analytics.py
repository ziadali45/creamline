"""Vendor audit period analytics: scores, movement, re-audit cover.

The vendor-audits register names the latest audit per vendor as of a
date; this is the period cohort behind it. Audits are judged by
``audited_on`` in the period, void counted beside, weak below the
shared ``WEAK_SCORE_BP``. Movement compares each vendor's latest
period audit with its latest earlier audit, and timeliness reads
the gap since the previous audit against that audit's re-audit
interval (weak scores halve the wait, one home in agreements), so
a late re-audit is named with its days over. Coverage is read at
period end over the vendor register. Each entity is scanned once
and grouped in memory; no per-row store calls.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import pairwise

from creamline.declarations import Record
from creamline.domain_agreements import WEAK_SCORE_BP, reaudit_interval_days
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    cells_of,
    code_list,
    distinct_of,
    distribution,
    grouped_by,
    ordered_by,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    repeat_names,
    share_of,
    sorted_codes,
    top_of,
)
from creamline.units import date_of, mean_of, period_bounds, previous_period

_AUDIT_BASIS = {
    "cohort": "vendor_audit audited_on in period, recorded; void beside",
    "weak": f"score_bp below {WEAK_SCORE_BP}",
    "movement": "latest period audit vs latest earlier audit, per vendor",
    "timeliness": "gap since previous audit vs its re-audit interval",
    "coverage": "latest recorded audit on or before period end, per vendor",
    "gaps": "severity, corrective actions, cost, duration, scope unrecorded",
}
_AUDIT_GAPS = dict.fromkeys(
    ("findings_severity", "corrective_actions", "audit_cost_cents",
     "duration_minutes", "scope")
)  # fmt: skip


def _score(row: Record) -> int:
    return int(str(row["score_bp"] or 0))


def _findings(row: Record) -> int:
    return int(str(row["findings_count"] or 0))


def _weak(vendor_rows: list[Record]) -> list[Record]:
    return [row for row in vendor_rows if _score(row) < WEAK_SCORE_BP]


def _headline(vendor_rows: list[Record], voided: list[Record]) -> dict[str, object]:
    weak = _weak(vendor_rows)
    strong = [row for row in vendor_rows if _score(row) >= WEAK_SCORE_BP]
    bands = {
        "below_5000": sum(1 for row in vendor_rows if _score(row) < 5000),
        "5000_6999": sum(1 for row in vendor_rows if 5000 <= _score(row) < WEAK_SCORE_BP),
        "7000_8499": sum(1 for row in vendor_rows if WEAK_SCORE_BP <= _score(row) < 8500),
        "8500_plus": sum(1 for row in vendor_rows if _score(row) >= 8500),
    }
    return {
        "audits": len(vendor_rows),
        "void_audits": len(voided),
        "score_bp": distribution(_score(row) for row in vendor_rows),
        "score_bands": bands,
        "weak_audits": code_list(ordered_by(weak, "audited_on")),
        "weak_bp": share_of(weak, vendor_rows),
        "findings": distribution(_findings(row) for row in vendor_rows),
        "zero_finding_audits": sorted_codes(vendor_rows, lambda row: _findings(row) == 0),
        "weak_mean_findings": mean_of(_findings(row) for row in weak),
        "strong_mean_findings": mean_of(_findings(row) for row in strong),
        "weak_without_findings": sorted_codes(weak, lambda row: _findings(row) == 0),
        "strong_with_many_findings": sorted_codes(strong, lambda row: _findings(row) >= 5),
        "vendors_audited": distinct_of(vendor_rows, "vendor"),
        "auditor_count": distinct_of(vendor_rows, "auditor"),
    }


def _auditor_cells(vendor_rows: list[Record]) -> dict[str, object]:
    by_auditor = grouped_by(vendor_rows, "auditor")
    cohort_mean = mean_of(_score(row) for row in vendor_rows) or 0

    def cell(group: list[Record]) -> dict[str, object]:
        mean_score = mean_of(_score(row) for row in group)
        return {
            "audits": len(group),
            "mean_score_bp": mean_score,
            "deviation_bp": (mean_score - cohort_mean) if mean_score is not None else None,
            "weak": len(_weak(group)),
            "mean_findings": mean_of(_findings(row) for row in group),
            "vendors": distinct_of(group, "vendor"),
        }

    vendor_counts = {name: len(group) for name, group in by_auditor.items()}
    by_vendor = grouped_by(vendor_rows, "vendor")
    return {
        "cells": cells_of(by_auditor, cell),
        "repeat_auditors": repeat_names(vendor_counts),
        "busiest_auditor": top_of(vendor_counts, len(vendor_rows), "audits"),
        "single_auditor_vendors": sorted(
            vendor for vendor, group in by_vendor.items() if distinct_of(group, "auditor") == 1
        ),
    }


def _vendor_figures(
    vendor_rows: list[Record], history: list[Record], vendors: dict[str, Record]
) -> dict[str, object]:
    recorded = [row for row in history if row["status"] == "recorded"]
    by_vendor = grouped_by(recorded, "vendor")
    period_codes = set(code_list(vendor_rows))
    movements: list[tuple[int, str]] = []
    first_ever: list[str] = []
    intervals: list[int] = []
    overdue: list[dict[str, object]] = []
    judged = 0
    for vendor, group in by_vendor.items():
        ordered = ordered_by(group, "audited_on")
        period_rows_for = [row for row in ordered if str(row["code"]) in period_codes]
        if not period_rows_for:
            continue
        earlier = [
            row for row in ordered if str(row["audited_on"]) < str(period_rows_for[0]["audited_on"])
        ]
        if earlier:
            movements.append((_score(period_rows_for[-1]) - _score(earlier[-1]), vendor))
        else:
            first_ever.append(vendor)
        for previous, current in pairwise(ordered):
            if str(current["code"]) not in period_codes:
                continue
            judged += 1
            gap = (
                (date_of(current["audited_on"]) or date.min)
                - (date_of(previous["audited_on"]) or date.min)
            ).days
            intervals.append(gap)
            allowed = reaudit_interval_days(_score(previous))
            if gap > allowed:
                overdue.append(
                    {
                        "code": str(current["code"]),
                        "vendor": vendor,
                        "gap_days": gap,
                        "days_over": gap - allowed,
                    }
                )
    overdue.sort(key=lambda row: (-int(str(row["days_over"])), str(row["code"])))
    gains = [move for move in movements if move[0] > 0]
    drops = [move for move in movements if move[0] < 0]
    by_period_vendor = grouped_by(vendor_rows, "vendor")

    def cell(group: list[Record]) -> dict[str, object]:
        latest = ordered_by(group, "audited_on")[-1]
        vendor = vendors.get(str(group[0]["vendor"]), {})
        return {"audits": len(group), "latest_score_bp": _score(latest),
                "mean_score_bp": mean_of(_score(row) for row in group),
                "weak": len(_weak(group)),
                "supplies": str(vendor.get("supplies") or "unknown")}  # fmt: skip

    vendor_counts = {name: len(group) for name, group in by_period_vendor.items()}
    return {
        "cells": cells_of(by_period_vendor, cell),
        "repeat_vendors": repeat_names(vendor_counts),
        "first_ever_audits": sorted(first_ever),
        "improved": sorted(vendor for delta, vendor in gains),
        "declined": sorted(vendor for delta, vendor in drops),
        "unchanged": sorted(vendor for delta, vendor in movements if delta == 0),
        "biggest_gain": ({"vendor": max(gains)[1], "delta_bp": max(gains)[0]} if gains else None),
        "biggest_drop": ({"vendor": min(drops)[1], "delta_bp": min(drops)[0]} if drops else None),
        "reaudit_gap_days": distribution(intervals),
        "overdue_at_audit": overdue,
        "on_time_bp": ratio_bp_or_none(judged - len(overdue), judged),
    }


def _coverage(history: list[Record], vendors: dict[str, Record], end: date) -> dict[str, object]:
    recorded = [
        row
        for row in history
        if row["status"] == "recorded" and str(row["audited_on"]) <= end.isoformat()
    ]
    by_vendor = grouped_by(recorded, "vendor")
    covered: list[str] = []
    overdue: list[dict[str, object]] = []
    due_soon: list[dict[str, object]] = []
    for code in sorted(vendors):
        group = by_vendor.get(code)
        if not group:
            continue
        latest = ordered_by(group, "audited_on")[-1]
        audited = date_of(latest["audited_on"]) or end
        next_due = audited + timedelta(days=reaudit_interval_days(_score(latest)))
        vendor_entry = {
            "vendor": code,
            "next_due_on": next_due.isoformat(),
            "days_left": (next_due - end).days,
        }
        if next_due > end:
            covered.append(code)
            if (next_due - end).days <= 180:
                due_soon.append(vendor_entry)
        else:
            overdue.append(vendor_entry)
    due_soon.sort(key=lambda row: (str(row["next_due_on"]), str(row["vendor"])))
    by_supplies = grouped_by(list(vendors.values()), "supplies")
    supplies_cells = {
        name: {"vendors": len(group),
               "covered": sum(1 for row in group if str(row["code"]) in covered),
               "cover_bp": ratio_bp_or_none(
                   sum(1 for row in group if str(row["code"]) in covered), len(group))}
        for name, group in sorted(by_supplies.items())
    }  # fmt: skip
    return {
        "vendors": len(vendors),
        "covered": len(covered),
        "cover_bp": ratio_bp_or_none(len(covered), len(vendors)),
        "never_audited": sorted(code for code in vendors if code not in by_vendor),
        "overdue": overdue,
        "due_within_180_days": due_soon,
        "by_supplies": supplies_cells,
    }


def vendor_audit_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Audit scores, movement, re-audit timeliness and cover for a period."""
    end = period_bounds(period)[1]
    dated = period_rows(store, "vendor_audit", "audited_on", period)
    vendor_rows = [row for row in dated if row["status"] == "recorded"]
    voided = [row for row in dated if row["status"] == "void"]
    history = store.all_records("vendor_audit")
    vendors = records_by_code(store, "vendor")
    previous = [
        row
        for row in period_rows(store, "vendor_audit", "audited_on", previous_period(period))
        if row["status"] == "recorded"
    ]
    mean_now = mean_of(_score(row) for row in vendor_rows)
    mean_before = mean_of(_score(row) for row in previous)
    weak_now = share_of(_weak(vendor_rows), vendor_rows)
    weak_before = share_of(_weak(previous), previous)
    vendor_audit_sections: dict[str, object] = {
        "auditors": _auditor_cells(vendor_rows),
        "vendors": _vendor_figures(vendor_rows, history, vendors),
        "coverage": _coverage(history, vendors, end),
        "previous": {
            "audits": len(previous),
            "mean_score_bp": mean_before,
            "mean_delta_bp": (
                mean_now - mean_before if mean_now is not None and mean_before is not None else None
            ),
            "weak_bp": weak_before,
            "weak_delta_bp": (
                weak_now - weak_before if weak_now is not None and weak_before is not None else None
            ),
        },
    }
    audit_sections = {**_headline(vendor_rows, voided), **vendor_audit_sections}
    return analytics_report(period, _AUDIT_BASIS, audit_sections, gaps=_AUDIT_GAPS)
