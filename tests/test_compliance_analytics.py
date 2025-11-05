"""Compliance analytics: exact inspection, action, certificate figures."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses
from test_compliance import seed_action, seed_certificate, seed_inspection

from creamline.domain_compliance_analytics import compliance_analytics_report

# code, inspected_on, result, authority, scope, inspector, next_due_on, closed
_INSPECTIONS = (
    ("m1", "2026-05-12", "pass", "Food Standards", "cold store", "Hart", "2026-11-12", True),
    ("m2", "2026-05-20", "conditional", "Retailer", "make room", "Osei", "2026-08-20", False),
    ("i1", "2026-06-02", "pass", "Food Standards", "cold store", "Hart", "2027-06-02", True),
    ("i2", "2026-06-05", "conditional", "Food Standards", "make room", "Hart", "2026-09-05", False),
    ("i3", "2026-06-10", "fail", "Retailer", "make room", "Osei", "2026-07-25", False),
    ("i4", "2026-06-15", "conditional", "Retailer", "packaging hall", "Osei", None, False),
    ("i5", "2026-06-20", "pass", "", "cold store", "Hart", "2026-06-28", True),
    ("i6", "2026-06-25", "fail", "Food Standards", "aging caves", "Pryce", "2026-08-10", False),
)
# code, inspection, due_on, done_on, owner, end status
_ACTIONS = (
    ("a1", "i2", "2026-06-12", "2026-06-10", "mia", "done"),
    ("a2", "i2", "2026-06-20", None, "mia", "open"),
    ("a3", "i3", "2026-06-18", "2026-06-25", "tom", "done"),
    ("a4", "i3", "2026-05-28", None, "tom", "open"),
    ("a5", "i6", "2026-07-15", None, "", "open"),
    ("a6", "m2", "2026-06-08", "2026-06-08", "mia", "done"),
    ("a7", "i1", "2026-06-22", None, "tom", "waived"),
    ("a8", "m1", "2026-05-20", "2026-05-19", "mia", "done"),
    ("a9", "m2", "2026-04-30", None, "", "open"),
)
# code, kind, issuer, reference, issued_on, expires_on, end status
_CERTIFICATES = (
    ("cert-a", "food_safety", "CertBody", "CB-1", "2026-06-01", "2027-06-01", "active"),
    ("cert-b", "organic", "CertBody", "CB-2", "2026-06-15", "2026-12-15", "active"),
    ("cert-c", "export_health", "ExportCo", "", "2025-07-01", "2026-07-20", "active"),
    ("cert-d", "animal_welfare", "WelfareOrg", "AW-1", "2025-01-01", "2026-08-15", "suspended"),
    ("cert-e", "food_safety", "CertBody", "CB-0", "2025-06-01", "2026-05-01", "active"),
    ("cert-f", "other", "CertBody", "CB-9", "2026-05-10", "2026-09-10", "active"),
    ("cert-g", "organic", "GreenCert", "GC-1", "2024-01-01", "2025-01-01", "expired"),
)


def seed_compliance(seeded: SeedStore) -> None:
    for code, on, result, authority, scope, inspector, next_due, closed in _INSPECTIONS:
        seed_inspection(
            seeded, code, inspected_on=on, result=result, authority=authority,
            scope=scope, inspector=inspector, next_due_on=next_due,
        )  # fmt: skip
        if closed:
            seeded.move("inspection", code, "closed")
    for code, inspection, due, done, owner, status in _ACTIONS:
        seed_action(
            seeded, code, inspection=inspection, description=f"{code} corrective work",
            due_on=due, done_on=done, owner=owner,
        )  # fmt: skip
        if status != "open":
            seeded.move("compliance_action", code, status)
    for code, kind, issuer, reference, issued, expires, status in _CERTIFICATES:
        seed_certificate(
            seeded, code, kind=kind, issuer=issuer, reference=reference,
            issued_on=issued, expires_on=expires,
        )  # fmt: skip
        if status != "active":
            seeded.move("certificate", code, status)


def test_inspection_cohort_and_assurance_gaps(seeded: SeedStore) -> None:
    seed_compliance(seeded)
    report = compliance_analytics_report(seeded, "2026-06")
    found = report["inspections"]
    assert isinstance(found, dict)
    assert found["inspections"] == 6
    assert found["by_result"] == {"pass": 2, "conditional": 2, "fail": 2}
    assert found["result_share_bp"] == {"pass": 3333, "conditional": 3333, "fail": 3333}
    assert found["by_status"] == {"closed": 2, "recorded": 4}
    assert found["closed_share_bp"] == 3333
    assert found["by_authority"] == {"Food Standards": 3, "Retailer": 2, "unstated": 1}
    assert found["repeat_authorities"] == {"Food Standards": 3, "Retailer": 2}
    assert found["repeat_scopes"] == {"cold store": 2, "make room": 2}
    assert found["by_inspector"] == {"Hart": 3, "Osei": 2, "Pryce": 1}
    assert found["unclosed_conditional_or_fail"] == ["i2", "i3", "i4", "i6"]
    assert found["actions_per_inspection"] == {
        "count": 6, "total": 6, "mean": 1, "median": 1, "min": 0, "max": 2,
    }  # fmt: skip
    assert found["conditional_or_fail_without_actions"] == ["i4"]
    assert found["pass_with_actions"] == ["i1"]
    assert found["next_due"] == {
        "missing": ["i4"],
        "interval_days": {"count": 5, "total": 556, "mean": 111, "median": 46,
                          "min": 8, "max": 365},
        "due_within_90_days_after_end": ["i2", "i3", "i6"],
        "passed_at_period_end": ["i5"],
    }  # fmt: skip
    assert found["previous"] == {
        "period": "2026-05", "inspections": 2, "pass_share_bp": 5000,
        "pass_share_delta_bp": -1667,
    }  # fmt: skip
    assert found["finding_severity"] is None
    assert found["inspection_duration"] is None


def test_action_deadline_cohort_and_backlog(seeded: SeedStore) -> None:
    seed_compliance(seeded)
    actions = compliance_analytics_report(seeded, "2026-06")["actions"]
    assert isinstance(actions, dict)
    assert actions["due_in_period"] == {
        "actions": 5,
        "by_status": {"done": 3, "open": 1, "waived": 1},
        "done_share_bp": 6000,
        "waived_share_bp": 2000,
        "completion_lag_days": {"count": 3, "total": 5, "mean": 1, "median": 0,
                                "min": -2, "max": 7},
        "on_time_share_bp": 6667,
        "late_done": ["a3"],
        "done_without_done_on": [],
    }  # fmt: skip
    assert actions["done_in_period"] == {
        "actions": 3, "on_time_share_bp": 6667,
        "previous_actions": 1, "delta_bp": 20_000,
    }  # fmt: skip
    assert actions["open_backlog_at_period_end"] == {
        "actions": ["a2", "a4", "a9"],
        "age_days": {"count": 3, "total": 104, "mean": 34, "median": 33, "min": 10, "max": 61},
        "over_30_days": ["a4", "a9"],
        "by_owner": {"mia": 1, "tom": 1, "unstated": 1},
        "top_owner": {"name": "mia", "actions": 1, "share_bp": 3333},
        "missing_owner": ["a9"],
        "open_not_yet_due": 1,
    }  # fmt: skip
    assert actions["action_effort"] is None


def test_certificate_cover_and_expiry_horizon(seeded: SeedStore) -> None:
    seed_compliance(seeded)
    certs = compliance_analytics_report(seeded, "2026-06")["certificates"]
    assert isinstance(certs, dict)
    assert certs["issued_in_period"] == {
        "certificates": 2,
        "by_kind": {"food_safety": 1, "organic": 1},
        "by_issuer": {"CertBody": 2},
        "validity_days": {"count": 2, "total": 548, "mean": 274, "median": 274,
                          "min": 183, "max": 365},
        "previous_certificates": 1,
    }  # fmt: skip
    assert certs["register_by_status"] == {"active": 5, "expired": 1, "suspended": 1}
    cover = certs["active_cover_at_period_end"]
    assert isinstance(cover, dict)
    assert cover["certificates"] == ["cert-a", "cert-b", "cert-c", "cert-f"]
    assert cover["kinds_without_cover"] == ["animal_welfare"]
    assert cover["expiry_buckets"] == {
        "within_30_days": 1, "31_to_90_days": 1,
        "91_to_180_days": 1, "over_180_days": 1,
    }  # fmt: skip
    assert cover["remaining_days"] == {
        "count": 4, "total": 596, "mean": 149, "median": 120, "min": 20, "max": 336,
    }  # fmt: skip
    assert cover["soonest_expiry"] == {"code": "cert-c", "days_from_period_end": 20}
    assert cover["by_issuer"] == {"CertBody": 3, "ExportCo": 1}
    assert cover["top_issuer_share_bp"] == 7500
    assert cover["missing_reference"] == ["cert-c"]
    assert certs["active_but_expired_at_period_end"] == ["cert-e"]
    assert certs["suspended"] == ["cert-d"]
    assert certs["audit_score"] is None
    assert certs["renewal_lead_time"] is None


def test_empty_period_and_invalid_period(seeded: SeedStore) -> None:
    report = compliance_analytics_report(seeded, "2026-06")
    found, actions, certs = report["inspections"], report["actions"], report["certificates"]
    assert isinstance(found, dict) and isinstance(actions, dict) and isinstance(certs, dict)
    assert found["inspections"] == 0
    assert found["result_share_bp"] == {"pass": None, "conditional": None, "fail": None}
    assert actions["due_in_period"]["done_share_bp"] is None  # type: ignore[index]
    assert actions["open_backlog_at_period_end"]["top_owner"] is None  # type: ignore[index]
    cover = certs["active_cover_at_period_end"]
    assert isinstance(cover, dict)
    assert cover["soonest_expiry"] is None
    assert cover["kinds_without_cover"] == [
        "food_safety", "organic", "export_health", "animal_welfare", "other",
    ]  # fmt: skip
    with refuses("invalid_period"):
        compliance_analytics_report(seeded, "June 2026")


def test_assurance_analytics_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("compliance").json("assurance-analytics", "2026-06")
    assert result["period"] == "2026-06"
    assert result["inspections"]["inspections"] == 0
