"""Compliance assurance analytics for one period.

The compliance summary lists overdue actions and expiring
certificates as they stand today; this is the period computation
behind it. Inspections are the cohort inspected in the period,
result and status as they stand, so a conditional or fail still
recorded at period end -- or carrying no corrective action at
all -- is named rather than averaged away. Actions are read on
two stated lenses: the deadline cohort due in the period with
completion lag, and the open backlog already due at period end,
aged and loaded by owner. Certificates issued in the period sit
beside active cover at period end, with expiry buckets and kinds
holding no cover. Gaps as ``None``: finding severity, inspection
duration, audit score, action effort, and renewal lead time are
unrecorded, so risk weighting is undeterminable.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    codes_where,
    count_by,
    count_where,
    distribution,
    grouped_by,
    in_period,
    ratio_bp_or_none,
    share_of,
    sorted_codes,
    sorted_counts,
)
from creamline.units import date_of, delta_bp, period_bounds, previous_period

_COMPLIANCE_BASIS = {
    "inspections": "inspected in period, result and status as stands at reading",
    "actions_due": "deadline cohort due in period; lag is done_on minus due_on",
    "backlog": "open actions due on or before period end, aged to period end",
    "certificates": "issued in period beside active cover issued<=end<=expires",
    "gaps": "severity, duration, audit score, effort, renewal lead None",
}
_KINDS = ("food_safety", "organic", "export_health", "animal_welfare", "other")
_RESULTS = ("pass", "conditional", "fail")


def _inspection_figures(
    inspections: list[Record], actions: list[Record], period: str, compliance_end: date
) -> dict[str, object]:
    cohort = in_period(inspections, "inspected_on", period)
    by_inspection = grouped_by(actions, "inspection")
    results = count_by(cohort, "result")
    intervals = [
        (due - seen).days for row in cohort
        if (seen := date_of(row["inspected_on"])) and (due := date_of(row.get("next_due_on")))
    ]  # fmt: skip
    next_due = [(str(row["code"]), date_of(row.get("next_due_on"))) for row in cohort]
    by_authority, by_scope = (
        sorted_counts(cohort, "authority", missing="unstated"),
        sorted_counts(cohort, "scope", missing="unstated"),
    )
    previous = in_period(inspections, "inspected_on", previous_period(period))
    previous_pass = ratio_bp_or_none(count_where(previous, "result", "pass"), len(previous))
    pass_share = ratio_bp_or_none(results.get("pass", 0), len(cohort))
    return {
        "inspections": len(cohort),
        "by_result": {name: results.get(name, 0) for name in _RESULTS},
        "by_status": sorted_counts(cohort, "status", missing="unstated"),
        "result_share_bp": {
            name: ratio_bp_or_none(results.get(name, 0), len(cohort)) for name in _RESULTS
        },
        "closed_share_bp": ratio_bp_or_none(count_where(cohort, "status", "closed"), len(cohort)),
        "by_authority": by_authority,
        "by_scope": by_scope,
        "by_inspector": sorted_counts(cohort, "inspector", missing="unstated"),
        "repeat_scopes": {name: n for name, n in by_scope.items() if n > 1},
        "repeat_authorities": {name: n for name, n in by_authority.items() if n > 1},
        "unclosed_conditional_or_fail": codes_where(
            cohort, lambda row: row["result"] != "pass" and row["status"] != "closed"
        ),
        "actions_per_inspection": distribution(
            len(by_inspection.get(str(row["code"]), [])) for row in cohort
        ),
        "conditional_or_fail_without_actions": codes_where(
            cohort,
            lambda row: row["result"] != "pass" and not by_inspection.get(str(row["code"])),
        ),
        "pass_with_actions": codes_where(
            cohort,
            lambda row: row["result"] == "pass" and bool(by_inspection.get(str(row["code"]))),
        ),
        "next_due": {
            "missing": codes_where(cohort, lambda row: not row.get("next_due_on")),
            "interval_days": distribution(intervals),
            "due_within_90_days_after_end": sorted(
                code
                for code, due in next_due
                if due is not None and 0 < (due - compliance_end).days <= 90
            ),
            "passed_at_period_end": sorted(
                code for code, due in next_due if due is not None and due <= compliance_end
            ),
        },
        "previous": {
            "period": previous_period(period),
            "inspections": len(previous),
            "pass_share_bp": previous_pass,
            "pass_share_delta_bp": (
                pass_share - previous_pass
                if pass_share is not None and previous_pass is not None
                else None
            ),
        },
        "finding_severity": None,
        "inspection_duration": None,
    }


def _action_figures(actions: list[Record], period: str, compliance_end: date) -> dict[str, object]:
    due_cohort = in_period(actions, "due_on", period)
    done = [row for row in due_cohort if row["status"] == "done"]
    lags = [
        (done_on - due_on).days for row in done
        if (done_on := date_of(row.get("done_on"))) and (due_on := date_of(row["due_on"]))
    ]  # fmt: skip
    done_in_period = [
        row for row in in_period(actions, "done_on", period) if row["status"] == "done"
    ]
    done_in_period_on_time = sum(
        1
        for row in done_in_period
        if (done_on := date_of(row.get("done_on"))) is not None
        and (due_on := date_of(row["due_on"])) is not None
        and done_on <= due_on
    )
    backlog = [
        row
        for row in actions
        if row["status"] == "open"
        and (due_on := date_of(row["due_on"])) is not None
        and due_on <= compliance_end
    ]
    ages = [(compliance_end - due).days for row in backlog if (due := date_of(row["due_on"]))]
    owners = sorted_counts(backlog, "owner", missing="unstated")
    ranked_owners = sorted(owners.items(), key=lambda item: (-item[1], item[0]))
    top_owner = (
        {"name": ranked_owners[0][0], "actions": ranked_owners[0][1],
         "share_bp": ratio_bp_or_none(ranked_owners[0][1], len(backlog))}
        if ranked_owners else None
    )  # fmt: skip
    previous_done = [
        row for row in in_period(actions, "done_on", previous_period(period))
        if row["status"] == "done"
    ]  # fmt: skip
    return {
        "due_in_period": {
            "actions": len(due_cohort),
            "by_status": sorted_counts(due_cohort, "status", missing="unstated"),
            "done_share_bp": share_of(done, due_cohort),
            "waived_share_bp": ratio_bp_or_none(
                count_where(due_cohort, "status", "waived"), len(due_cohort)
            ),
            "completion_lag_days": distribution(lags),
            "on_time_share_bp": ratio_bp_or_none(sum(1 for lag in lags if lag <= 0), len(lags)),
            "late_done": sorted(
                str(row["code"])
                for row in done
                if (done_on := date_of(row.get("done_on"))) is not None
                and (due_on := date_of(row["due_on"])) is not None
                and done_on > due_on
            ),
            "done_without_done_on": codes_where(done, lambda row: not row.get("done_on")),
        },
        "done_in_period": {
            "actions": len(done_in_period),
            "on_time_share_bp": ratio_bp_or_none(done_in_period_on_time, len(done_in_period)),
            "previous_actions": len(previous_done),
            "delta_bp": delta_bp(len(done_in_period), len(previous_done)),
        },
        "open_backlog_at_period_end": {
            "actions": sorted_codes(backlog),
            "age_days": distribution(ages),
            "over_30_days": sorted(
                str(row["code"])
                for row in backlog
                if (due_on := date_of(row["due_on"])) is not None
                and (compliance_end - due_on).days > 30
            ),
            "by_owner": owners,
            "top_owner": top_owner,
            "missing_owner": codes_where(backlog, lambda row: not row.get("owner")),
            "open_not_yet_due": sum(
                1
                for row in actions
                if row["status"] == "open"
                and (due_on := date_of(row["due_on"])) is not None
                and due_on > compliance_end
            ),
        },
        "action_effort": None,
    }


def _certificate_figures(
    certificates: list[Record], period: str, compliance_end: date
) -> dict[str, object]:
    issued = in_period(certificates, "issued_on", period)
    validity = [
        (expires - issued_day).days
        for row in issued
        if (issued_day := date_of(row["issued_on"])) and (expires := date_of(row["expires_on"]))
    ]
    covering = [
        row
        for row in certificates
        if row["status"] == "active"
        and (compliance_start := date_of(row["issued_on"])) is not None
        and (expires := date_of(row["expires_on"])) is not None
        and compliance_start <= compliance_end <= expires
    ]
    remaining_by_code = {
        str(row["code"]): (expires - compliance_end).days
        for row in covering
        if (expires := date_of(row["expires_on"])) is not None
    }
    remaining = list(remaining_by_code.values())
    soonest = sorted(remaining_by_code.items(), key=lambda item: (item[1], item[0]))[:1]
    issuers = sorted_counts(covering, "issuer", missing="unstated")
    top_issuer = sorted(issuers.items(), key=lambda item: (-item[1], item[0]))[:1]
    covered_kinds = {str(row["kind"]) for row in covering}
    return {
        "issued_in_period": {
            "certificates": len(issued),
            "by_kind": sorted_counts(issued, "kind", missing="unstated"),
            "by_issuer": sorted_counts(issued, "issuer", missing="unstated"),
            "validity_days": distribution(validity),
            "previous_certificates": len(
                in_period(certificates, "issued_on", previous_period(period))
            ),
        },
        "register_by_status": sorted_counts(certificates, "status", missing="unstated"),
        "active_cover_at_period_end": {
            "certificates": sorted_codes(covering),
            "by_kind": sorted_counts(covering, "kind", missing="unstated"),
            "kinds_without_cover": [kind for kind in _KINDS if kind not in covered_kinds],
            "expiry_buckets": {
                "within_30_days": sum(1 for d in remaining if d <= 30),
                "31_to_90_days": sum(1 for d in remaining if 30 < d <= 90),
                "91_to_180_days": sum(1 for d in remaining if 90 < d <= 180),
                "over_180_days": sum(1 for d in remaining if d > 180),
            },
            "remaining_days": distribution(remaining),
            "soonest_expiry": (
                {"code": soonest[0][0], "days_from_period_end": soonest[0][1]} if soonest else None
            ),
            "by_issuer": issuers,
            "top_issuer_share_bp": ratio_bp_or_none(
                top_issuer[0][1] if top_issuer else 0, len(covering)
            ),
            "missing_reference": codes_where(covering, lambda row: not row.get("reference")),
        },
        "active_but_expired_at_period_end": codes_where(
            certificates,
            lambda row: (
                row["status"] == "active"
                and (expires := date_of(row["expires_on"])) is not None
                and expires < compliance_end
            ),
        ),
        "suspended": codes_where(certificates, lambda row: row["status"] == "suspended"),
        "audit_score": None,
        "renewal_lead_time": None,
    }


def compliance_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Period inspection outcomes, action closure, certificate cover."""
    _compliance_start, compliance_end = period_bounds(period)
    inspections = store.all_records("inspection")
    actions = store.all_records("compliance_action")
    certificates = store.all_records("certificate")
    compliance_sections: dict[str, object] = {
        "inspections": _inspection_figures(inspections, actions, period, compliance_end),
        "actions": _action_figures(actions, period, compliance_end),
        "certificates": _certificate_figures(certificates, period, compliance_end),
    }
    return analytics_report(period, _COMPLIANCE_BASIS, compliance_sections)
