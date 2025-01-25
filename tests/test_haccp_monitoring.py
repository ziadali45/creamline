"""HACCP monitoring: limits, breaches, incidents, exercises, notices."""

from __future__ import annotations

from datetime import date

from conftest import MAKER, QA, Cli, SeedStore, refuses, seed_customer, seeder
from test_packaging import seed_lot
from test_safety import seed_recall

from creamline.domain_haccp_reports import (
    exercise_report,
    incident_register,
    limit_register,
    monitoring_compliance,
    notification_coverage,
)

seed_limit = seeder(
    "critical_limit",
    {
        "checkpoint": "pasteuriser-outlet",
        "parameter": "temperature_mdeg",
        "minimum_value": 71500,
        "maximum_value": 76000,
        "unit": "milli-degrees C",
        "monitoring_interval_minutes": 30,
        "corrective_procedure": "divert and re-pasteurise",
    },
    code="limit-past",
)
seed_monitoring = seeder(
    "monitoring_record",
    {
        "limit": "limit-past",
        "recorded_on": "2026-06-02",
        "recorded_at": "08:30",
        "measured_value": 72800,
        "within_limit": 1,
        "operator": "mia",
    },
    code="mon-1",
)
seed_incident = seeder(
    "deviation_incident",
    {
        "monitoring": "mon-breach",
        "detected_on": "2026-06-02",
        "severity": "critical",
        "product_held_grams": 240_000,
        "disposition": "rework",
    },
    code="inc-1",
)
seed_exercise = seeder(
    "recall_exercise",
    {
        "scenario": "listeria in washed-rind lot",
        "exercised_on": "2026-06-15",
        "target_minutes": 120,
        "traced_minutes": 95,
        "lots_total": 14,
        "lots_traced": 14,
        "customers_total": 9,
        "customers_reached": 9,
    },
    code="ex-1",
)
seed_notification = seeder(
    "customer_notification",
    {
        "recall": "recall-1",
        "customer": "deli",
        "notified_on": "2026-06-16",
        "channel": "email",
    },
    code="note-1",
)


def _breach(seeded: SeedStore) -> None:
    seed_limit(seeded)
    seed_monitoring(seeded)
    seed_monitoring(seeded, "mon-breach", recorded_at="09:00", measured_value=70200, within_limit=0)


def test_limit_band_and_uniqueness(seeded: SeedStore) -> None:
    with refuses("critical_limit_band_inverted"):
        seed_limit(seeded, "limit-bad", minimum_value=77000)
    seed_limit(seeded)
    with refuses("critical_limit_already_active"):
        seed_limit(seeded, "limit-again", maximum_value=75000)
    seeded.transition("critical_limit", "limit-past", "superseded", QA)
    replacement = seed_limit(seeded, "limit-past-2", maximum_value=75000)
    assert replacement["status"] == "active"


def test_monitoring_verdict_must_match_band(seeded: SeedStore) -> None:
    seed_limit(seeded)
    with refuses("monitoring_time_shape"):
        seed_monitoring(seeded, "mon-time", recorded_at="8am")
    with refuses("monitoring_verdict_mismatch"):
        seed_monitoring(seeded, "mon-lie", measured_value=70200, within_limit=1)
    with refuses("monitoring_verdict_mismatch"):
        seed_monitoring(seeded, "mon-shy", measured_value=72800, within_limit=0)
    seed_monitoring(seeded)
    seed_monitoring(seeded, "mon-breach", recorded_at="09:00", measured_value=70200, within_limit=0)
    seed_monitoring(
        seeded, "mon-late", recorded_on="2026-06-03", recorded_at="08:00", measured_value=73000
    )
    report = monitoring_compliance(seeded, "2026-06")
    assert report["records"] == 3
    assert report["breaches"] == 1
    assert report["compliance_bp"] == 6667
    cell = report["by_checkpoint"]["pasteuriser-outlet"]
    assert cell == {"records": 3, "breaches": 1, "compliance_bp": 6667}
    assert report["breach_records"][0]["band"] == "71500-76000 milli-degrees C"
    register = limit_register(seeded, date(2026, 6, 4))
    assert register["active_limits"] == 1
    assert register["unmonitored"] == []
    assert register["currently_breaching"] == []
    assert register["limits"][0]["latest"]["code"] == "mon-late"


def test_incident_needs_breach_and_root_cause(seeded: SeedStore) -> None:
    _breach(seeded)
    with refuses("incident_without_breach"):
        seed_incident(seeded, "inc-fake", monitoring="mon-1")
    with refuses("incident_detected_before_breach"):
        seed_incident(seeded, "inc-early", detected_on="2026-06-01")
    seed_incident(seeded)
    with refuses("incident_already_open"):
        seed_incident(seeded, "inc-again")
    seeded.transition("deviation_incident", "inc-1", "contained", MAKER)
    with refuses("incident_root_cause_missing"):
        seeded.transition("deviation_incident", "inc-1", "closed", QA)
    seeded.update(
        "deviation_incident",
        "inc-1",
        {"root_cause": "steam trap failed", "closed_on": "2026-06-05"},
        MAKER,
    )
    closed = seeded.transition("deviation_incident", "inc-1", "closed", QA)
    assert closed["status"] == "closed"
    register = incident_register(seeded, date(2026, 6, 10))
    assert register["open_count"] == 0
    assert register["held_grams"] == 0


def test_incident_register_open_critical_first(seeded: SeedStore) -> None:
    _breach(seeded)
    seed_incident(seeded)
    register = incident_register(seeded, date(2026, 6, 9))
    assert register["open_count"] == 1
    assert register["critical_open"] == 1
    assert register["held_grams"] == 240_000
    assert register["oldest_open_age_days"] == 7
    assert register["incidents"][0]["checkpoint"] == "pasteuriser-outlet"


def test_exercise_pass_evidence_and_review(seeded: SeedStore) -> None:
    with refuses("exercise_traced_exceeds_scope"):
        seed_exercise(seeded, "ex-over", lots_traced=15)
    with refuses("exercise_reached_exceeds_scope"):
        seed_exercise(seeded, "ex-over2", customers_reached=10)
    seed_exercise(seeded)
    seeded.transition("recall_exercise", "ex-1", "running", MAKER)
    seeded.transition("recall_exercise", "ex-1", "completed", MAKER)
    with refuses("exercise_gaps_missing"):
        seeded.transition("recall_exercise", "ex-1", "reviewed", QA)
    seeded.update("recall_exercise", "ex-1", {"gaps_found": "none found"}, MAKER)
    seeded.transition("recall_exercise", "ex-1", "reviewed", QA)
    seed_exercise(
        seeded,
        "ex-slow",
        exercised_on="2026-06-20",
        traced_minutes=180,
        lots_traced=11,
        customers_reached=7,
    )
    seeded.transition("recall_exercise", "ex-slow", "running", MAKER)
    with refuses("exercise_not_passed"):
        seeded.transition("recall_exercise", "ex-slow", "completed", MAKER)
    seeded.transition("recall_exercise", "ex-slow", "failed", MAKER)
    report = exercise_report(seeded, "2026-06")
    assert report["finished"] == 2
    assert report["passed"] == 1
    assert report["pass_rate_bp"] == 5000
    assert report["fastest_trace_minutes"] == 95
    assert report["unreviewed"] == 1
    slow = next(row for row in report["exercises"] if row["code"] == "ex-slow")
    assert slow["lot_trace_bp"] == 7857
    assert slow["passed"] is False


def test_notification_coverage_and_resend(seeded: SeedStore) -> None:
    seed_lot(seeded)
    seed_recall(seeded)
    seed_customer(seeded)
    seed_notification(seeded)
    with refuses("notification_already_sent"):
        seed_notification(seeded, "note-again")
    with refuses("notification_acknowledged_before_sent"):
        seeded.update("customer_notification", "note-1", {"acknowledged_on": "2026-06-15"}, MAKER)
    seeded.transition("customer_notification", "note-1", "bounced", MAKER)
    seeded.transition("customer_notification", "note-1", "resent", MAKER)
    seeded.update(
        "customer_notification",
        "note-1",
        {"acknowledged_on": "2026-06-18", "response": "stock quarantined"},
        MAKER,
    )
    seeded.transition("customer_notification", "note-1", "acknowledged", QA)
    coverage = notification_coverage(seeded, "recall-1")
    assert coverage["acknowledged"] == 1
    assert coverage["acknowledgement_bp"] == 10000
    assert coverage["by_channel"] == {"email": 1}
    assert coverage["bounced_awaiting_resend"] == 0
    assert coverage["lot"] == "lot-1"


def test_haccp_commands_through_cli(cli: Cli) -> None:
    cli.add_actor()
    cli.add(
        "safety",
        "critical-limit",
        "limit-past",
        checkpoint="pasteuriser-outlet",
        parameter="temperature_mdeg",
        minimum_value=71500,
        maximum_value=76000,
        unit="milli-degrees C",
        monitoring_interval_minutes=30,
    )
    cli.add(
        "safety",
        "monitoring-record",
        "mon-1",
        limit="limit-past",
        recorded_on="2026-06-02",
        recorded_at="08:30",
        measured_value=72800,
        within_limit=1,
        operator="mia",
    )
    compliance = cli.json("safety", "monitoring-compliance", "2026-06")
    assert compliance["compliance_bp"] == 10000
    incidents = cli.json("safety", "incident-register")
    assert incidents["open_count"] == 0
    exercises = cli.json("safety", "exercise-report", "2026-06")
    assert exercises["finished"] == 0
    limits = cli.json("safety", "limit-register")
    assert limits["active_limits"] == 1
    assert limits["unmonitored"] == []
