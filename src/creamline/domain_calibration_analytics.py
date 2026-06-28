"""Calibration period analytics: results, providers, cover, lateness.

The status report names equipment overdue today; this cohort view
asks how the period's calibrations went, who performed them, whether
each arrived before the previous certificate ran out, and what cover
the register held at period end. Void records are counted beside,
never in the figures; a missing provider or certificate is named,
never silently treated as internal or certified.
"""

from __future__ import annotations

from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    cells_of,
    codes_where,
    count_where,
    distinct_of,
    distribution,
    grouped_by,
    ordered_by,
    period_rows,
    ratio_bp_or_none,
    repeat_names,
    share_of,
    sorted_codes,
    sorted_counts,
    top_of,
)
from creamline.units import (
    WEEKDAYS,
    date_of,
    delta_or_none,
    mean_of,
    period_bounds,
    previous_period,
)

_CALIBRATION_BASIS = {"records": "calibrated_on in period, recorded; void counted beside",
          "interval_days": "due_on minus calibrated_on for the cohort record",
          "lateness": "calibrated_on minus previous recorded due_on, same equipment",
          "coverage": "latest recorded calibration on/before period end per equipment",
          "gaps": "cost, downtime, as-found error, technician, standard, readings None",
          }  # fmt: skip
_CALIBRATION_GAPS = dict.fromkeys(("cost_cents", "downtime_minutes", "as_found_error", "technician",
                       "standard_reference", "measured_values"))  # fmt: skip


def _provider(row: Record) -> str:
    return str(row.get("provider") or "unstated")


def _interval(row: Record) -> int | None:
    start, due = date_of(row.get("calibrated_on")), date_of(row.get("due_on"))
    return (due - start).days if start and due else None


def _result_bp(rows: list[Record], result: str) -> int | None:
    return ratio_bp_or_none(sum(1 for r in rows if r["result"] == result), len(rows))


def _provider_figures(rows: list[Record]) -> dict[str, object]:
    by_provider = grouped_by(rows, _provider)

    def cell(group: list[Record]) -> dict[str, object]:
        return {"records": len(group),
                "pass": count_where(group, "result", "pass"),
                "adjusted": count_where(group, "result", "adjusted"),
                "fail": count_where(group, "result", "fail"),
                "pass_bp": _result_bp(group, "pass"),
                "mean_interval_days": mean_of(
                    d for r in group if (d := _interval(r)) is not None),
                "missing_certificates": sum(
                    1 for r in group if not str(r.get("certificate_reference") or "").strip()),
                "equipment": distinct_of(group, "equipment"),
                "share_bp": share_of(group, rows)}  # fmt: skip

    calibration_counts = {name: len(group) for name, group in by_provider.items()}
    return {"providers": len(by_provider), "cells": cells_of(by_provider, cell),
            "repeat_providers": repeat_names(calibration_counts),
            "top_provider": top_of(calibration_counts, len(rows), "records"),
            "unstated_records": calibration_counts.get("unstated", 0),
            "unstated_share_bp": ratio_bp_or_none(calibration_counts.get("unstated", 0), len(rows)),
            }  # fmt: skip


def _equipment_figures(
    rows: list[Record], history: dict[str, list[Record]], end: date
) -> dict[str, object]:
    by_equipment = grouped_by(rows, "equipment")

    def ordered(group: list[Record]) -> list[Record]:
        return ordered_by(group, "calibrated_on")

    def _past(group: list[Record]) -> list[Record]:
        code = str(group[0]["equipment"])
        return ordered(
            [r for r in history.get(code, []) if str(r["calibrated_on"]) <= end.isoformat()]
        )

    def cell(group: list[Record]) -> dict[str, object]:
        latest = ordered(group)[-1]
        return {"records": len(group), "by_result": sorted_counts(group, "result"),
                "latest_result": str(latest["result"]),
                "latest_on": str(latest["calibrated_on"]),
                "providers": len({_provider(r) for r in group}),
                "recovered_after_fail": _recovered(_past(group))}  # fmt: skip

    lags: list[int] = []
    late: list[dict[str, object]] = []
    first = 0
    for row in rows:
        prior = [
            r
            for r in history.get(str(row["equipment"]), [])
            if str(r["calibrated_on"]) < str(row["calibrated_on"])
            or (
                str(r["calibrated_on"]) == str(row["calibrated_on"])
                and str(r["code"]) < str(row["code"])
            )
        ]
        if not prior:
            first += 1
            continue
        previous = ordered(prior)[-1]
        due, done = date_of(previous.get("due_on")), date_of(row.get("calibrated_on"))
        if due is None or done is None:
            continue
        lag = (done - due).days
        lags.append(lag)
        if lag > 0:
            late.append({"record": str(row["code"]), "equipment": str(row["equipment"]),
                         "lag_days": lag, "previous_due_on": str(previous["due_on"])})  # fmt: skip
    return {"equipment": len(by_equipment), "cells": cells_of(by_equipment, cell),
            "repeat_equipment": sorted(c for c, g in by_equipment.items() if len(g) >= 2),
            "with_fail": sorted(c for c, g in by_equipment.items()
                                if any(r["result"] == "fail" for r in g)),
            "with_adjusted": sorted(c for c, g in by_equipment.items()
                                    if any(r["result"] == "adjusted" for r in g)),
            "recovered_after_fail": sorted(
                c for c, g in by_equipment.items() if _recovered(_past(g))),
            "fail_without_later_record": sorted(
                c for c, g in by_equipment.items()
                if _past(g) and _past(g)[-1]["result"] == "fail"),
            "first_calibrations": first,
            "lateness_days": distribution(lags),
            "late_records": sorted(late, key=lambda r: str(r["record"])),
            "on_time_bp": ratio_bp_or_none(sum(1 for lag in lags if lag <= 0), len(lags)),
            }  # fmt: skip


def _recovered(ordered: list[Record]) -> bool:
    results = [str(row["result"]) for row in ordered]
    return any(
        result == "fail" and any(later != "fail" for later in results[index + 1 :])
        for index, result in enumerate(results)
    )


def _coverage(store: Store, history: dict[str, list[Record]], end: date) -> dict[str, object]:
    fleet = store.all_records("equipment")
    register = [row for row in fleet if row["status"] != "retired"]
    retired = len(fleet) - len(register)
    states: dict[str, str] = {}
    expired: list[dict[str, object]] = []
    failed: list[dict[str, object]] = []
    never: list[str] = []
    first_after_end: list[str] = []
    due_left: list[tuple[int, str, str]] = []
    for item in register:
        code = str(item["code"])
        past = [r for r in history.get(code, []) if str(r["calibrated_on"]) <= end.isoformat()]
        if not past:
            states[code] = "never"
            never.append(code)
            if history.get(code):
                first_after_end.append(code)
            continue
        latest = ordered_by(past, "calibrated_on")[-1]
        due = date_of(latest.get("due_on")) or end
        entry: dict[str, object] = {"equipment": code, "result": str(latest["result"]),
                 "calibrated_on": str(latest["calibrated_on"]),
                 "due_on": str(latest["due_on"])}  # fmt: skip
        if latest["result"] == "fail":
            states[code] = "failed"
            failed.append(entry)
        elif due <= end:
            states[code] = "expired"
            expired.append({**entry, "days_overdue": (end - due).days})
        else:
            states[code] = "covered"
            due_left.append(((due - end).days, code, str(latest["due_on"])))
    kinds = grouped_by(register, "kind")

    def kind_cell(group: list[Record]) -> dict[str, object]:
        tally = {
            state: sum(1 for r in group if states[str(r["code"])] == state)
            for state in ("covered", "expired", "failed", "never")
        }
        return {"equipment": len(group), **tally,
                "cover_bp": ratio_bp_or_none(tally["covered"], len(group))}  # fmt: skip

    calibration_buckets = {"within_30": sum(1 for d, _, _ in due_left if d <= 30),
               "days_31_90": sum(1 for d, _, _ in due_left if 30 < d <= 90),
               "days_91_180": sum(1 for d, _, _ in due_left if 90 < d <= 180),
               "over_180": sum(1 for d, _, _ in due_left if d > 180)}  # fmt: skip
    soonest = min(due_left) if due_left else None
    covered = sum(1 for state in states.values() if state == "covered")
    return {"register_equipment": len(register), "retired_excluded": retired,
            "covered": covered, "expired": len(expired), "failed_latest": len(failed),
            "never_calibrated": sorted(never),
            "first_calibration_after_end": sorted(first_after_end),
            "cover_bp": ratio_bp_or_none(covered, len(register)),
            "expired_register": sorted(expired, key=lambda r: str(r["equipment"])),
            "failed_register": sorted(failed, key=lambda r: str(r["equipment"])),
            "due_buckets": calibration_buckets,
            "soonest_due": ({"equipment": soonest[1], "due_on": soonest[2],
                             "days_left": soonest[0]} if soonest else None),
            "by_kind": cells_of(kinds, kind_cell)}  # fmt: skip


def calibration_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Calibration cohort for a period: results, providers, cover, lateness."""
    dated = period_rows(store, "calibration_record", "calibrated_on", period)
    rows = [row for row in dated if row["status"] == "recorded"]
    history = grouped_by(
        [r for r in store.all_records("calibration_record") if r["status"] == "recorded"],
        "equipment",
    )
    end = period_bounds(period)[1]
    days = sorted({str(row["calibrated_on"]) for row in rows})
    intervals = [d for row in rows if (d := _interval(row)) is not None]
    certified = [row for row in rows if str(row.get("certificate_reference") or "").strip()]
    certificates = [str(row["certificate_reference"]).strip() for row in certified]
    by_certificate = grouped_by(certified, lambda row: str(row["certificate_reference"]).strip())
    duplicates = {
        ref: sorted_codes(group) for ref, group in sorted(by_certificate.items()) if len(group) >= 2
    }
    prior = [
        row
        for row in period_rows(
            store, "calibration_record", "calibrated_on", previous_period(period)
        )
        if row["status"] == "recorded"
    ]
    pass_bp, prior_pass = _result_bp(rows, "pass"), _result_bp(prior, "pass")
    usable = count_where(rows, "result", ("pass", "adjusted"))
    records = {"count": len(rows), "void_records": len(dated) - len(rows),
               "by_result": sorted_counts(rows, "result"),
               "pass_bp": pass_bp, "adjusted_bp": _result_bp(rows, "adjusted"),
               "fail_bp": _result_bp(rows, "fail"),
               "usable_bp": ratio_bp_or_none(usable, len(rows)),
               "by_weekday": sorted_counts(rows, lambda r: WEEKDAYS[day.weekday()]
                                           if (day := date_of(r["calibrated_on"])) else ""),
               "active_days": len(days),
               "day_gaps": distribution(
                   (date.fromisoformat(b) - date.fromisoformat(a)).days
                   for a, b in pairwise(days)),
               "interval_days": distribution(intervals),
               "short_interval": sorted_codes(
                   rows, lambda r: (_interval(r) or 0) <= 30 and _interval(r) is not None),
               "long_interval": sorted_codes(
                   rows, lambda r: (_interval(r) or 0) >= 365),
               "due_in_period": sum(1 for r in rows if str(r["due_on"]).startswith(period)),
               "due_by_period_end": sum(
                   1 for r in rows if str(r["due_on"]) <= end.isoformat()),
               "certificate_missing": codes_where(
                   rows, lambda r: not str(r.get("certificate_reference") or "").strip()),
               "certificates": len(set(certificates)),
               "duplicate_certificates": duplicates,
               "mean_interval_days": mean_of(intervals)}  # fmt: skip
    previous = {"records": len(prior), "pass_bp": prior_pass,
                "pass_bp_delta_bp": delta_or_none(pass_bp, prior_pass),
                "records_delta_bp": delta_or_none(len(rows), len(prior)),
                "fail_bp": _result_bp(prior, "fail")}  # fmt: skip
    calibration_sections: dict[str, object] = {
        "records": records,
        "providers": _provider_figures(rows),
        "equipment": _equipment_figures(rows, history, end),
        "coverage": _coverage(store, history, end),
        "previous": previous,
    }
    return analytics_report(
        period, dict(_CALIBRATION_BASIS), calibration_sections, gaps=dict(_CALIBRATION_GAPS)
    )
