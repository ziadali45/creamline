"""Finance agreement: cohort agreement cells."""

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


def jentry_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # journal_entry dates


def dnotice_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # dunning_notice dates


def btransaction_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))  # bank_transaction dates


def _in(day: date | None, start: date, end: date) -> bool:
    return day is not None and start <= day <= end


def jentry_cells(
    jentry_all: list[Record], jentry_start: date, jentry_end: date
) -> dict[str, object]:
    jentry_period = [
        r for r in jentry_all if _in(jentry_day(r, "posted_on"), jentry_start, jentry_end)
    ]
    jentry_live = [r for r in jentry_period if r["status"] in ("draft", "approved")]
    jentry_closed = [r for r in jentry_period if r["status"] in ("posted", "void")]
    jentry_groups = grouped_by(jentry_period, "source")
    jentry_cells: dict[str, dict[str, object]] = {}
    for jentry_name in sorted(jentry_groups):
        jentry_own = jentry_groups[jentry_name]
        jentry_share = ratio_bp_or_none(len(jentry_own), len(jentry_period))
        jentry_mean = total_of(jentry_own, "version") // len(jentry_own) if jentry_own else None
        jentry_live_n = sum(1 for r in jentry_own if r["status"] in ("draft", "approved"))
        jentry_p_own_total = total_of(jentry_own, "version")
        jentry_cells[jentry_name] = {
            "jentry_count": len(jentry_own), "jentry_share_bp": jentry_share,
            "jentry_version_total": jentry_p_own_total, "jentry_own_count": len(jentry_own),
            "jentry_by_status": count_by(jentry_own, "status"),
            "jentry_codes": sorted(str(r["code"]) for r in jentry_own),
            "jentry_version_mean": jentry_mean, "jentry_live": jentry_live_n,
        }  # fmt: skip
    jentry_tot0 = total_of(jentry_period, "version")
    jentry_ranked = sorted(jentry_period, key=lambda r: (-int_field(r, "version"), str(r["code"])))
    jentry_days = sorted(d for r in jentry_period if (d := jentry_day(r, "posted_on")))
    jentry_weekend = sum(1 for d in jentry_days if d.weekday() >= 5)
    jentry_lags = [int_field(r, "version") - int_field(r, "version") for r in jentry_period]
    jentry_matrix = {
        f"{g}|{st}": n
        for g in sorted(jentry_groups)
        for st, n in sorted(count_by(jentry_groups[g], "status").items())
    }
    jentry_p_dist = distribution(int_field(r, "version") for r in jentry_period)
    jentry_top = top_of(
        {k: len(v) for k, v in jentry_groups.items()}, len(jentry_period), "jentry_rows"
    )
    jentry_zero = sorted(str(r["code"]) for r in jentry_period if not int_field(r, "version"))
    jentry_lag_dist = distribution(jentry_lags)
    jentry_span = (jentry_days[-1] - jentry_days[0]).days if len(jentry_days) > 1 else None
    jentry_live_bp = ratio_bp_or_none(len(jentry_live), len(jentry_period))
    jentry_largest = str(jentry_ranked[0]["code"]) if jentry_ranked else None
    jentry_smallest = str(jentry_ranked[-1]["code"]) if jentry_ranked else None
    jentry_earliest = jentry_days[0].isoformat() if jentry_days else None
    jentry_latest = jentry_days[-1].isoformat() if jentry_days else None
    return {
        "jentry_period_count": len(jentry_period), "jentry_all_count": len(jentry_all),
        "jentry_by_status": count_by(jentry_period, "status"),
        "jentry_live_count": len(jentry_live), "jentry_closed_count": len(jentry_closed),
        "jentry_live_bp": jentry_live_bp, "jentry_version_total": jentry_tot0,
        "jentry_version_distribution": jentry_p_dist, "jentry_lag_distribution": jentry_lag_dist,
        "jentry_weekend_count": jentry_weekend, "jentry_distinct_source": len(jentry_groups),
        "jentry_top_source": jentry_top, "jentry_largest": jentry_largest,
        "jentry_smallest": jentry_smallest, "jentry_zero_version": jentry_zero,
        "jentry_earliest": jentry_earliest, "jentry_latest": jentry_latest,
        "jentry_span_days": jentry_span,
        "jentry_live_codes": sorted(str(r["code"]) for r in jentry_live),
        "jentry_closed_codes": sorted(str(r["code"]) for r in jentry_closed),
        "jentry_status_matrix": jentry_matrix, "by_source": jentry_cells,
    }  # fmt: skip


def dnotice_cells(
    dnotice_all: list[Record], dnotice_start: date, dnotice_end: date
) -> dict[str, object]:
    dnotice_period = [
        r for r in dnotice_all if _in(dnotice_day(r, "sent_on"), dnotice_start, dnotice_end)
    ]
    dnotice_live = [r for r in dnotice_period if r["status"] in ("sent", "acknowledged")]
    dnotice_closed = [r for r in dnotice_period if r["status"] in ("void",)]
    dnotice_groups = grouped_by(dnotice_period, "channel")
    dnotice_cells: dict[str, dict[str, object]] = {}
    for dnotice_name in sorted(dnotice_groups):
        dnotice_own = dnotice_groups[dnotice_name]
        dnotice_share = ratio_bp_or_none(len(dnotice_own), len(dnotice_period))
        dnotice_mean = total_of(dnotice_own, "level") // len(dnotice_own) if dnotice_own else None
        dnotice_live_n = sum(1 for r in dnotice_own if r["status"] in ("sent", "acknowledged"))
        dnotice_p_own_total = total_of(dnotice_own, "level")
        dnotice_sec_own_total = total_of(dnotice_own, "fee_cents")
        dnotice_cells[dnotice_name] = {
            "dnotice_count": len(dnotice_own), "dnotice_share_bp": dnotice_share,
            "dnotice_level_total": dnotice_p_own_total,
            "dnotice_fee_cents_total": dnotice_sec_own_total,
            "dnotice_by_status": count_by(dnotice_own, "status"),
            "dnotice_codes": sorted(str(r["code"]) for r in dnotice_own),
            "dnotice_level_mean": dnotice_mean, "dnotice_live": dnotice_live_n,
        }  # fmt: skip
    dnotice_tot0 = total_of(dnotice_period, "level")
    dnotice_tot1 = total_of(dnotice_period, "fee_cents")
    dnotice_ranked = sorted(dnotice_period, key=lambda r: (-int_field(r, "level"), str(r["code"])))
    dnotice_days = sorted(d for r in dnotice_period if (d := dnotice_day(r, "sent_on")))
    dnotice_weekend = sum(1 for d in dnotice_days if d.weekday() >= 5)
    dnotice_lags = [int_field(r, "fee_cents") - int_field(r, "level") for r in dnotice_period]
    dnotice_matrix = {
        f"{g}|{st}": n
        for g in sorted(dnotice_groups)
        for st, n in sorted(count_by(dnotice_groups[g], "status").items())
    }
    dnotice_p_dist = distribution(int_field(r, "level") for r in dnotice_period)
    dnotice_sec_dist = distribution(int_field(r, "fee_cents") for r in dnotice_period)
    dnotice_top = top_of(
        {k: len(v) for k, v in dnotice_groups.items()}, len(dnotice_period), "dnotice_rows"
    )
    dnotice_zero = sorted(str(r["code"]) for r in dnotice_period if not int_field(r, "level"))
    dnotice_per_bp = ratio_bp_or_none(dnotice_tot1, dnotice_tot0)
    dnotice_lag_dist = distribution(dnotice_lags)
    dnotice_span = (dnotice_days[-1] - dnotice_days[0]).days if len(dnotice_days) > 1 else None
    dnotice_live_bp = ratio_bp_or_none(len(dnotice_live), len(dnotice_period))
    dnotice_largest = str(dnotice_ranked[0]["code"]) if dnotice_ranked else None
    dnotice_smallest = str(dnotice_ranked[-1]["code"]) if dnotice_ranked else None
    dnotice_earliest = dnotice_days[0].isoformat() if dnotice_days else None
    dnotice_latest = dnotice_days[-1].isoformat() if dnotice_days else None
    return {
        "dnotice_period_count": len(dnotice_period), "dnotice_all_count": len(dnotice_all),
        "dnotice_by_status": count_by(dnotice_period, "status"),
        "dnotice_live_count": len(dnotice_live), "dnotice_closed_count": len(dnotice_closed),
        "dnotice_live_bp": dnotice_live_bp, "dnotice_level_total": dnotice_tot0,
        "dnotice_fee_cents_total": dnotice_tot1, "dnotice_level_distribution": dnotice_p_dist,
        "dnotice_fee_cents_distribution": dnotice_sec_dist,
        "dnotice_lag_distribution": dnotice_lag_dist, "dnotice_weekend_count": dnotice_weekend,
        "dnotice_distinct_channel": len(dnotice_groups), "dnotice_top_channel": dnotice_top,
        "dnotice_largest": dnotice_largest, "dnotice_smallest": dnotice_smallest,
        "dnotice_zero_level": dnotice_zero, "dnotice_earliest": dnotice_earliest,
        "dnotice_latest": dnotice_latest, "dnotice_span_days": dnotice_span,
        "dnotice_fee_cents_per_level_bp": dnotice_per_bp,
        "dnotice_live_codes": sorted(str(r["code"]) for r in dnotice_live),
        "dnotice_closed_codes": sorted(str(r["code"]) for r in dnotice_closed),
        "dnotice_status_matrix": dnotice_matrix, "by_channel": dnotice_cells,
    }  # fmt: skip


def btransaction_cells(
    btransaction_all: list[Record], btransaction_start: date, btransaction_end: date
) -> dict[str, object]:
    btransaction_period = [
        r
        for r in btransaction_all
        if _in(btransaction_day(r, "booked_on"), btransaction_start, btransaction_end)
    ]
    btransaction_live = [r for r in btransaction_period if r["status"] in ("unmatched",)]
    btransaction_closed = [r for r in btransaction_period if r["status"] in ("matched", "ignored")]
    btransaction_groups = grouped_by(btransaction_period, "description")
    btransaction_cells: dict[str, dict[str, object]] = {}
    for btransaction_name in sorted(btransaction_groups):
        btransaction_own = btransaction_groups[btransaction_name]
        btransaction_share = ratio_bp_or_none(len(btransaction_own), len(btransaction_period))
        btransaction_mean = (
            total_of(btransaction_own, "amount_cents") // len(btransaction_own)
            if btransaction_own
            else None
        )
        btransaction_live_n = sum(1 for r in btransaction_own if r["status"] in ("unmatched",))
        btransaction_p_own_total = total_of(btransaction_own, "amount_cents")
        btransaction_cells[btransaction_name] = {
            "btransaction_count": len(btransaction_own),
            "btransaction_share_bp": btransaction_share,
            "btransaction_amount_cents_total": btransaction_p_own_total,
            "btransaction_own_count": len(btransaction_own),
            "btransaction_by_status": count_by(btransaction_own, "status"),
            "btransaction_codes": sorted(str(r["code"]) for r in btransaction_own),
            "btransaction_amount_cents_mean": btransaction_mean,
            "btransaction_live": btransaction_live_n,
        }  # fmt: skip
    btransaction_tot0 = total_of(btransaction_period, "amount_cents")
    btransaction_ranked = sorted(
        btransaction_period, key=lambda r: (-int_field(r, "amount_cents"), str(r["code"]))
    )
    btransaction_days = sorted(
        d for r in btransaction_period if (d := btransaction_day(r, "booked_on"))
    )
    btransaction_weekend = sum(1 for d in btransaction_days if d.weekday() >= 5)
    btransaction_lags = [
        int_field(r, "amount_cents") - int_field(r, "amount_cents") for r in btransaction_period
    ]
    btransaction_matrix = {
        f"{g}|{st}": n
        for g in sorted(btransaction_groups)
        for st, n in sorted(count_by(btransaction_groups[g], "status").items())
    }
    btransaction_p_dist = distribution(int_field(r, "amount_cents") for r in btransaction_period)
    btransaction_top = top_of(
        {k: len(v) for k, v in btransaction_groups.items()},
        len(btransaction_period),
        "btransaction_rows",
    )
    btransaction_zero = sorted(
        str(r["code"]) for r in btransaction_period if not int_field(r, "amount_cents")
    )
    btransaction_lag_dist = distribution(btransaction_lags)
    btransaction_span = (
        (btransaction_days[-1] - btransaction_days[0]).days if len(btransaction_days) > 1 else None
    )
    btransaction_live_bp = ratio_bp_or_none(len(btransaction_live), len(btransaction_period))
    btransaction_largest = str(btransaction_ranked[0]["code"]) if btransaction_ranked else None
    btransaction_smallest = str(btransaction_ranked[-1]["code"]) if btransaction_ranked else None
    btransaction_earliest = btransaction_days[0].isoformat() if btransaction_days else None
    btransaction_latest = btransaction_days[-1].isoformat() if btransaction_days else None
    return {
        "btransaction_period_count": len(btransaction_period),
        "btransaction_all_count": len(btransaction_all),
        "btransaction_by_status": count_by(btransaction_period, "status"),
        "btransaction_live_count": len(btransaction_live),
        "btransaction_closed_count": len(btransaction_closed),
        "btransaction_live_bp": btransaction_live_bp,
        "btransaction_amount_cents_total": btransaction_tot0,
        "btransaction_amount_cents_distribution": btransaction_p_dist,
        "btransaction_lag_distribution": btransaction_lag_dist,
        "btransaction_weekend_count": btransaction_weekend,
        "btransaction_distinct_description": len(btransaction_groups),
        "btransaction_top_description": btransaction_top,
        "btransaction_largest": btransaction_largest,
        "btransaction_smallest": btransaction_smallest,
        "btransaction_zero_amount_cents": btransaction_zero,
        "btransaction_earliest": btransaction_earliest,
        "btransaction_latest": btransaction_latest, "btransaction_span_days": btransaction_span,
        "btransaction_live_codes": sorted(str(r["code"]) for r in btransaction_live),
        "btransaction_closed_codes": sorted(str(r["code"]) for r in btransaction_closed),
        "btransaction_status_matrix": btransaction_matrix, "by_description": btransaction_cells,
    }  # fmt: skip
