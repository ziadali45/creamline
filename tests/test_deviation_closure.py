"""Deviation closure: closure days, SLA pressure, repeats, linkage."""

from __future__ import annotations

from conftest import QA, SeedStore, refuses_period
from test_haccp_monitoring import seed_incident, seed_limit, seed_monitoring
from test_safety_actions import seed_action

from creamline.domain_deviation_closure import deviation_closure_report
from creamline.summaries import distribution, median_of


def _deviation_closure_scenario(seeded: SeedStore) -> None:
    seed_limit(seeded)
    seed_limit(seeded, "limit-cold", checkpoint="cold-store", minimum_value=0, maximum_value=5000)
    for code, checkpoint in (("limit-brine", "brine-tank"), ("limit-idle", "aging-room")):
        seed_limit(
            seeded,
            code,
            checkpoint=checkpoint,
            parameter="ph_milli",
            minimum_value=5000,
            maximum_value=7000,
            unit="milli-pH",
        )
    seed_monitoring(seeded, "mon-ok1")
    seed_monitoring(
        seeded, "mon-ok2", limit="limit-cold", recorded_on="2026-06-06", measured_value=3000
    )
    breaches = [
        ("mon-b1", "limit-past", "2026-06-02", 70200),
        ("mon-b2", "limit-past", "2026-06-03", 70200),
        ("mon-b3", "limit-past", "2026-06-10", 70200),
        ("mon-b6", "limit-past", "2026-06-28", 70200),
        ("mon-b4", "limit-cold", "2026-06-05", 9000),
        ("mon-b5", "limit-cold", "2026-06-01", 9000),
        ("mon-b7", "limit-brine", "2026-06-15", 8000),
    ]
    for code, limit, on, value in breaches:
        seed_monitoring(
            seeded,
            code,
            limit=limit,
            recorded_on=on,
            recorded_at="09:00",
            measured_value=value,
            within_limit=0,
        )
    incidents = [
        ("inc-1", "mon-b1", "2026-06-02", "critical", 10_000, "probe drift", "2026-06-05"),
        ("inc-2", "mon-b2", "2026-06-03", "critical", 10_000, "probe drift", "2026-06-20"),
        ("inc-3", "mon-b3", "2026-06-10", "major", 1000, "", ""),
        ("inc-4", "mon-b4", "2026-06-05", "minor", 2000, "door left open", ""),
        ("inc-5", "mon-b5", "2026-06-01", "critical", 4000, "compressor trip", ""),
        ("inc-6", "mon-b6", "2026-06-28", "minor", 500, "", ""),
        ("inc-7", "mon-b7", "2026-06-15", "major", 3000, "probe drift", "2026-06-25"),
    ]
    for code, monitoring, on, severity, held, cause, closed_on in incidents:
        seed_incident(
            seeded,
            code,
            monitoring=monitoring,
            detected_on=on,
            severity=severity,
            product_held_grams=held,
            root_cause=cause or None,
        )
        if closed_on:
            seeded.move("deviation_incident", code, "contained")
            seeded.update("deviation_incident", code, closed_on=closed_on)
            seeded.transition("deviation_incident", code, "closed", QA)
    seeded.move("deviation_incident", "inc-3", "contained")
    actions = [
        ("ca-1", "audit", "inc-1", "2026-06-03", "2026-06-20", {}),
        (
            "ca-2",
            "inspection",
            "mon-b2",
            "2026-06-04",
            "2026-06-15",
            {"completed_on": "2026-06-18"},
        ),
        ("ca-3", "audit", "inc-3", "2026-06-11", "2026-07-15", {}),
        ("ca-9", "audit", "other-thing", "2026-06-01", "2026-06-10", {}),
    ]
    for code, source_type, source_code, opened, due, extra in actions:
        seed_action(
            seeded,
            code,
            source_type=source_type,
            source_code=source_code,
            opened_on=opened,
            due_on=due,
            **extra,
        )
    seeded.move("corrective_action", "ca-2", "completed")
    seeded.move("corrective_action", "ca-3", "in_progress")


def test_closure_sla_repeats_and_linkage(seeded: SeedStore) -> None:
    _deviation_closure_scenario(seeded)
    report = deviation_closure_report(seeded, "2026-06")
    assert report["period_end"] == "2026-06-30"
    assert report["sla_days"] == {"critical": 7, "major": 30, "minor": 90}
    assert report["incidents"] == 7
    assert report["by_severity"] == {"minor": 2, "major": 2, "critical": 3}
    assert report["by_status"] == {"closed": 3, "contained": 1, "open": 3}
    by_limit = {row["limit"]: row for row in report["by_limit"]}  # type: ignore[union-attr]
    assert by_limit["limit-past"]["incidents"] == 4
    assert by_limit["limit-past"]["share_bp"] == 5714
    assert by_limit["limit-past"]["closed"] == 2
    assert by_limit["limit-cold"]["incidents"] == 2
    assert [row["limit"] for row in report["repeat_limits"]] == ["limit-past", "limit-cold"]  # type: ignore[union-attr]
    assert report["repeat_share_bp"] == 8571
    closure = report["closure_days"]  # type: ignore[assignment]
    assert (closure["count"], closure["total"], closure["mean"]) == (3, 30, 10)
    assert (closure["median"], closure["min"], closure["max"]) == (10, 3, 17)
    critical = closure["by_severity"]["critical"]
    assert (critical["count"], critical["mean"], critical["median"], critical["max"]) == (
        2,
        10,
        10,
        17,
    )
    assert closure["by_severity"]["major"]["median"] == 10
    assert closure["by_severity"]["minor"]["count"] == 0
    assert closure["by_severity"]["minor"]["mean"] is None
    assert closure["closed_late"] == [
        {
            "code": "inc-2",
            "severity": "critical",
            "closure_days": 17,
            "sla_days": 7,
            "days_late": 10,
        }
    ]
    assert closure["within_sla_bp"] == 6667
    assert closure["closed_without_date"] == []
    open_rows = report["open"]  # type: ignore[assignment]
    assert open_rows["count"] == 4
    assert open_rows["age_buckets"] == {"0_7": 1, "8_30": 3, "31_90": 0, "91_plus": 0}
    assert open_rows["age_days"]["median"] == 22
    assert open_rows["overdue"] == [
        {
            "code": "inc-5",
            "severity": "critical",
            "status": "open",
            "age_days": 29,
            "sla_days": 7,
            "days_overdue": 22,
        }
    ]
    assert open_rows["held_grams"] == 7500
    assert open_rows["held_grams_by_severity"] == {"major": 1000, "minor": 2500, "critical": 4000}
    causes = report["root_causes"]  # type: ignore[assignment]
    assert causes["repeats"] == [{"root_cause": "probe drift", "incidents": 3}]
    assert (causes["missing_open"], causes["missing_closed"]) == (2, 0)
    linkage = report["corrective_linkage"]  # type: ignore[assignment]
    assert linkage["incidents_with_action"] == 3
    assert linkage["incidents_without_action"] == ["inc-4", "inc-5", "inc-6", "inc-7"]
    assert linkage["coverage_bp"] == 4286
    assert linkage["linked_actions"] == 3
    assert [row["code"] for row in linkage["actions_overdue"]] == ["ca-1"]
    assert linkage["actions_overdue"][0]["days_past_due"] == 10
    assert [row["code"] for row in linkage["verification_pending_past_due"]] == ["ca-2"]
    assert linkage["verification_pending_past_due"][0]["days_past_due"] == 15
    assert linkage["verified_actions"] == 0
    monitoring = report["monitoring"]  # type: ignore[assignment]
    assert (monitoring["records"], monitoring["breaches"]) == (9, 7)
    assert monitoring["deviation_bp"] == 7778
    rates = {row["limit"]: row["deviation_bp"] for row in monitoring["by_limit"]}
    assert rates == {"limit-brine": 10000, "limit-past": 8000, "limit-cold": 6667}
    assert monitoring["unmonitored_active_limits"] == ["limit-idle"]


def test_empty_period_and_distribution_shape(seeded: SeedStore) -> None:
    _deviation_closure_scenario(seeded)
    report = deviation_closure_report(seeded, "2026-05")
    assert report["incidents"] == 0
    assert report["by_severity"] == {"minor": 0, "major": 0, "critical": 0}
    assert report["repeat_share_bp"] is None
    assert report["closure_days"]["count"] == 0  # type: ignore[index]
    assert report["closure_days"]["median"] is None  # type: ignore[index]
    assert report["corrective_linkage"]["coverage_bp"] is None  # type: ignore[index]
    assert report["monitoring"]["deviation_bp"] is None  # type: ignore[index]
    assert report["monitoring"]["unmonitored_active_limits"] == [  # type: ignore[index]
        "limit-brine",
        "limit-cold",
        "limit-idle",
        "limit-past",
    ]
    refuses_period(lambda: deviation_closure_report(seeded, "2026-13"))
    assert median_of([1, 2, 3, 10]) == 2
    assert median_of([]) is None
    assert distribution([3, 17, 10]) == {
        "count": 3,
        "total": 30,
        "mean": 10,
        "median": 10,
        "min": 3,
        "max": 17,
    }
    assert distribution([])["mean"] is None
