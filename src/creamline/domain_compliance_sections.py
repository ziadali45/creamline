"""Compliance sections: cohort agreement cells."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    ratio_bp_or_none,
    top_of,
    total_of,
)
from creamline.units import date_of, int_field


def inspection_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # inspection dates


def caction_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # compliance_action dates


def certificate_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # certificate dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def inspection_cells(
    inspection_all: list[Record], inspection_start: date, inspection_end: date
) -> dict[str, object]:
    inspection_period = [
        r
        for r in inspection_all
        if _in(inspection_day(r, "inspected_on"), inspection_start, inspection_end)
    ]
    inspection_live = [r for r in inspection_period if r["status"] in ("recorded",)]
    inspection_closed = [r for r in inspection_period if r["status"] in ("closed", "void")]
    inspection_groups = grouped_by(inspection_period, "result")
    inspection_cells: dict[str, dict[str, object]] = {}
    for inspection_name in sorted(inspection_groups):
        inspection_own = inspection_groups[inspection_name]
        inspection_share = ratio_bp_or_none(len(inspection_own), len(inspection_period))
        inspection_mean = (
            total_of(inspection_own, "version") // len(inspection_own) if inspection_own else None
        )
        inspection_live_n = sum(1 for r in inspection_own if r["status"] in ("recorded",))
        inspection_p_own_total = total_of(inspection_own, "version")
        inspection_cells[inspection_name] = {
            "inspection_count": len(inspection_own), "inspection_share_bp": inspection_share,
            "inspection_version_total": inspection_p_own_total,
            "inspection_own_count": len(inspection_own),
            "inspection_by_status": count_by(inspection_own, "status"),
            "inspection_codes": sorted(str(r["code"]) for r in inspection_own),
            "inspection_version_mean": inspection_mean, "inspection_live": inspection_live_n,
        }  # fmt: skip
    inspection_tot0 = total_of(inspection_period, "version")
    inspection_ranked = sorted(
        inspection_period, key=lambda r: (-int_field(r, "version"), str(r["code"]))
    )
    inspection_days = sorted(
        d for r in inspection_period if (d := inspection_day(r, "inspected_on"))
    )
    inspection_weekend = sum(1 for d in inspection_days if d.weekday() >= 5)
    inspection_lags = [
        (a - b).days
        for r in inspection_period
        if (a := inspection_day(r, "next_due_on")) and (b := inspection_day(r, "inspected_on"))
    ]
    inspection_matrix = {
        f"{g}|{st}": n
        for g in sorted(inspection_groups)
        for st, n in sorted(count_by(inspection_groups[g], "status").items())
    }
    inspection_p_dist = distribution(int_field(r, "version") for r in inspection_period)
    inspection_top = top_of(
        {k: len(v) for k, v in inspection_groups.items()}, len(inspection_period), "inspection_rows"
    )
    inspection_zero = sorted(
        str(r["code"]) for r in inspection_period if not int_field(r, "version")
    )
    inspection_missing = sorted(str(r["code"]) for r in inspection_period if not r.get("authority"))
    inspection_with_n = sum(1 for r in inspection_period if r.get("authority"))
    inspection_with_bp = ratio_bp_or_none(inspection_with_n, len(inspection_period))
    inspection_lag_dist = distribution(inspection_lags)
    inspection_span = (
        (inspection_days[-1] - inspection_days[0]).days if len(inspection_days) > 1 else None
    )
    inspection_live_bp = ratio_bp_or_none(len(inspection_live), len(inspection_period))
    inspection_largest = str(inspection_ranked[0]["code"]) if inspection_ranked else None
    inspection_smallest = str(inspection_ranked[-1]["code"]) if inspection_ranked else None
    inspection_earliest = inspection_days[0].isoformat() if inspection_days else None
    inspection_latest = inspection_days[-1].isoformat() if inspection_days else None
    return {
        "inspection_period_count": len(inspection_period),
        "inspection_all_count": len(inspection_all),
        "inspection_by_status": count_by(inspection_period, "status"),
        "inspection_live_count": len(inspection_live),
        "inspection_closed_count": len(inspection_closed),
        "inspection_live_bp": inspection_live_bp, "inspection_version_total": inspection_tot0,
        "inspection_version_distribution": inspection_p_dist,
        "inspection_lag_distribution": inspection_lag_dist,
        "inspection_weekend_count": inspection_weekend,
        "inspection_distinct_result": len(inspection_groups),
        "inspection_top_result": inspection_top, "inspection_largest": inspection_largest,
        "inspection_smallest": inspection_smallest, "inspection_zero_version": inspection_zero,
        "inspection_missing_authority": inspection_missing,
        "inspection_with_authority_bp": inspection_with_bp,
        "inspection_earliest": inspection_earliest, "inspection_latest": inspection_latest,
        "inspection_span_days": inspection_span,
        "inspection_live_codes": sorted(str(r["code"]) for r in inspection_live),
        "inspection_closed_codes": sorted(str(r["code"]) for r in inspection_closed),
        "inspection_status_matrix": inspection_matrix, "by_result": inspection_cells,
    }  # fmt: skip


def caction_cells(
    caction_all: list[Record], caction_start: date, caction_end: date
) -> dict[str, object]:
    caction_period = [
        r for r in caction_all if _in(caction_day(r, "due_on"), caction_start, caction_end)
    ]
    caction_live = [r for r in caction_period if r["status"] in ("open",)]
    caction_closed = [r for r in caction_period if r["status"] in ("done", "waived")]
    caction_groups = grouped_by(caction_period, "owner")
    caction_cells: dict[str, dict[str, object]] = {}
    for caction_name in sorted(caction_groups):
        caction_own = caction_groups[caction_name]
        caction_share = ratio_bp_or_none(len(caction_own), len(caction_period))
        caction_mean = total_of(caction_own, "version") // len(caction_own) if caction_own else None
        caction_live_n = sum(1 for r in caction_own if r["status"] in ("open",))
        caction_p_own_total = total_of(caction_own, "version")
        caction_cells[caction_name] = {
            "caction_count": len(caction_own), "caction_share_bp": caction_share,
            "caction_version_total": caction_p_own_total, "caction_own_count": len(caction_own),
            "caction_by_status": count_by(caction_own, "status"),
            "caction_codes": sorted(str(r["code"]) for r in caction_own),
            "caction_version_mean": caction_mean, "caction_live": caction_live_n,
        }  # fmt: skip
    caction_tot0 = total_of(caction_period, "version")
    caction_ranked = sorted(
        caction_period, key=lambda r: (-int_field(r, "version"), str(r["code"]))
    )
    caction_days = sorted(d for r in caction_period if (d := caction_day(r, "due_on")))
    caction_weekend = sum(1 for d in caction_days if d.weekday() >= 5)
    caction_lags = [
        (a - b).days
        for r in caction_period
        if (a := caction_day(r, "done_on")) and (b := caction_day(r, "due_on"))
    ]
    caction_matrix = {
        f"{g}|{st}": n
        for g in sorted(caction_groups)
        for st, n in sorted(count_by(caction_groups[g], "status").items())
    }
    caction_p_dist = distribution(int_field(r, "version") for r in caction_period)
    caction_top = top_of(
        {k: len(v) for k, v in caction_groups.items()}, len(caction_period), "caction_rows"
    )
    caction_zero = sorted(str(r["code"]) for r in caction_period if not int_field(r, "version"))
    caction_missing = sorted(str(r["code"]) for r in caction_period if not r.get("done_on"))
    caction_with_n = sum(1 for r in caction_period if r.get("done_on"))
    caction_with_bp = ratio_bp_or_none(caction_with_n, len(caction_period))
    caction_lag_dist = distribution(caction_lags)
    caction_span = (caction_days[-1] - caction_days[0]).days if len(caction_days) > 1 else None
    caction_live_bp = ratio_bp_or_none(len(caction_live), len(caction_period))
    caction_largest = str(caction_ranked[0]["code"]) if caction_ranked else None
    caction_smallest = str(caction_ranked[-1]["code"]) if caction_ranked else None
    caction_earliest = caction_days[0].isoformat() if caction_days else None
    caction_latest = caction_days[-1].isoformat() if caction_days else None
    return {
        "caction_period_count": len(caction_period), "caction_all_count": len(caction_all),
        "caction_by_status": count_by(caction_period, "status"),
        "caction_live_count": len(caction_live), "caction_closed_count": len(caction_closed),
        "caction_live_bp": caction_live_bp, "caction_version_total": caction_tot0,
        "caction_version_distribution": caction_p_dist,
        "caction_lag_distribution": caction_lag_dist, "caction_weekend_count": caction_weekend,
        "caction_distinct_owner": len(caction_groups), "caction_top_owner": caction_top,
        "caction_largest": caction_largest, "caction_smallest": caction_smallest,
        "caction_zero_version": caction_zero, "caction_missing_done_on": caction_missing,
        "caction_with_done_on_bp": caction_with_bp, "caction_earliest": caction_earliest,
        "caction_latest": caction_latest, "caction_span_days": caction_span,
        "caction_live_codes": sorted(str(r["code"]) for r in caction_live),
        "caction_closed_codes": sorted(str(r["code"]) for r in caction_closed),
        "caction_status_matrix": caction_matrix, "by_owner": caction_cells,
    }  # fmt: skip


def certificate_cells(
    certificate_all: list[Record], certificate_start: date, certificate_end: date
) -> dict[str, object]:
    certificate_period = [
        r
        for r in certificate_all
        if _in(certificate_day(r, "issued_on"), certificate_start, certificate_end)
    ]
    certificate_live = [r for r in certificate_period if r["status"] in ("active", "suspended")]
    certificate_closed = [r for r in certificate_period if r["status"] in ("expired",)]
    certificate_groups = grouped_by(certificate_period, "kind")
    certificate_cells: dict[str, dict[str, object]] = {}
    for certificate_name in sorted(certificate_groups):
        certificate_own = certificate_groups[certificate_name]
        certificate_share = ratio_bp_or_none(len(certificate_own), len(certificate_period))
        certificate_mean = (
            total_of(certificate_own, "version") // len(certificate_own)
            if certificate_own
            else None
        )
        certificate_live_n = sum(
            1 for r in certificate_own if r["status"] in ("active", "suspended")
        )
        certificate_p_own_total = total_of(certificate_own, "version")
        certificate_cells[certificate_name] = {
            "certificate_count": len(certificate_own), "certificate_share_bp": certificate_share,
            "certificate_version_total": certificate_p_own_total,
            "certificate_own_count": len(certificate_own),
            "certificate_by_status": count_by(certificate_own, "status"),
            "certificate_codes": sorted(str(r["code"]) for r in certificate_own),
            "certificate_version_mean": certificate_mean, "certificate_live": certificate_live_n,
        }  # fmt: skip
    certificate_tot0 = total_of(certificate_period, "version")
    certificate_ranked = sorted(
        certificate_period, key=lambda r: (-int_field(r, "version"), str(r["code"]))
    )
    certificate_days = sorted(
        d for r in certificate_period if (d := certificate_day(r, "issued_on"))
    )
    certificate_weekend = sum(1 for d in certificate_days if d.weekday() >= 5)
    certificate_lags = [
        (a - b).days
        for r in certificate_period
        if (a := certificate_day(r, "expires_on")) and (b := certificate_day(r, "issued_on"))
    ]
    certificate_matrix = {
        f"{g}|{st}": n
        for g in sorted(certificate_groups)
        for st, n in sorted(count_by(certificate_groups[g], "status").items())
    }
    certificate_p_dist = distribution(int_field(r, "version") for r in certificate_period)
    certificate_top = top_of(
        {k: len(v) for k, v in certificate_groups.items()},
        len(certificate_period),
        "certificate_rows",
    )
    certificate_zero = sorted(
        str(r["code"]) for r in certificate_period if not int_field(r, "version")
    )
    certificate_missing = sorted(
        str(r["code"]) for r in certificate_period if not r.get("reference")
    )
    certificate_with_n = sum(1 for r in certificate_period if r.get("reference"))
    certificate_with_bp = ratio_bp_or_none(certificate_with_n, len(certificate_period))
    certificate_lag_dist = distribution(certificate_lags)
    certificate_span = (
        (certificate_days[-1] - certificate_days[0]).days if len(certificate_days) > 1 else None
    )
    certificate_live_bp = ratio_bp_or_none(len(certificate_live), len(certificate_period))
    certificate_largest = str(certificate_ranked[0]["code"]) if certificate_ranked else None
    certificate_smallest = str(certificate_ranked[-1]["code"]) if certificate_ranked else None
    certificate_earliest = certificate_days[0].isoformat() if certificate_days else None
    certificate_latest = certificate_days[-1].isoformat() if certificate_days else None
    return {
        "certificate_period_count": len(certificate_period),
        "certificate_all_count": len(certificate_all),
        "certificate_by_status": count_by(certificate_period, "status"),
        "certificate_live_count": len(certificate_live),
        "certificate_closed_count": len(certificate_closed),
        "certificate_live_bp": certificate_live_bp, "certificate_version_total": certificate_tot0,
        "certificate_version_distribution": certificate_p_dist,
        "certificate_lag_distribution": certificate_lag_dist,
        "certificate_weekend_count": certificate_weekend,
        "certificate_distinct_kind": len(certificate_groups),
        "certificate_top_kind": certificate_top, "certificate_largest": certificate_largest,
        "certificate_smallest": certificate_smallest,
        "certificate_zero_version": certificate_zero,
        "certificate_missing_reference": certificate_missing,
        "certificate_with_reference_bp": certificate_with_bp,
        "certificate_earliest": certificate_earliest, "certificate_latest": certificate_latest,
        "certificate_span_days": certificate_span,
        "certificate_live_codes": sorted(str(r["code"]) for r in certificate_live),
        "certificate_closed_codes": sorted(str(r["code"]) for r in certificate_closed),
        "certificate_status_matrix": certificate_matrix, "by_kind": certificate_cells,
    }  # fmt: skip
