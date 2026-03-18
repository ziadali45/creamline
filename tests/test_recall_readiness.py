"""Recall readiness: traced-scope coverage, score ranking, practice."""

from __future__ import annotations

from datetime import date

from conftest import QA, Cli, SeedStore
from test_haccp_monitoring import seed_exercise, seed_notification
from test_packaging import seed_lot
from test_safety import seed_link, seed_recall
from test_safety_actions import complete_drill, seed_drill

from creamline.domain_recall_readiness import recall_readiness_report

TODAY = date(2026, 9, 30)


def _recall_readiness_scenario(seeded: SeedStore) -> None:
    for code in ("cafe", "grocer", "hotel"):
        seeded.make("customer", code, name=code.title())
    seed_lot(seeded, "lot-1", units=100)
    seed_lot(seeded, "lot-2", units=40)
    seed_lot(seeded, "lot-3", units=25)
    links = [
        ("link-1", "lot-1", "deli"),
        ("link-2", "lot-1", "cafe"),
        ("link-3", "lot-1", "grocer"),
        ("link-4", "lot-2", "deli"),
        ("link-5", "lot-2", "hotel"),
        ("link-void", "lot-1", "hotel"),
    ]
    for code, lot, customer in links:
        seed_link(
            seeded,
            code,
            from_type="finished_lot",
            from_code=lot,
            to_type="customer",
            to_code=customer,
            relation="shipped_to",
            linked_on="2026-09-01",
        )
    seeded.move("trace_link", "link-void", "void")
    seed_recall(seeded, "recall-4", opened_on="2026-07-01")
    seeded.move("recall_case", "recall-4", "closed")
    seed_recall(seeded, "recall-1", opened_on="2026-09-20")
    seeded.move("recall_case", "recall-1", "contained")
    seed_recall(seeded, "recall-2", lot="lot-2", opened_on="2026-08-01", severity="critical")
    seed_recall(seeded, "recall-3", lot="lot-3", opened_on="2026-09-29", severity="low")
    notices = [
        ("note-1", "recall-1", "deli", "2026-09-21", "2026-09-22"),
        ("note-2", "recall-1", "cafe", "2026-09-23", ""),
        ("note-3", "recall-1", "hotel", "2026-09-25", ""),
        ("note-4", "recall-2", "deli", "2026-08-11", "2026-08-12"),
        ("note-5", "recall-4", "deli", "2026-07-02", ""),
        ("note-6", "recall-3", "deli", "2026-09-28", ""),
    ]
    for code, recall, customer, notified, acknowledged in notices:
        seed_notification(
            seeded,
            code,
            recall=recall,
            customer=customer,
            notified_on=notified,
            acknowledged_on=acknowledged or None,
        )
        if acknowledged:
            seeded.transition("customer_notification", code, "acknowledged", QA)
    seeded.move("customer_notification", "note-3", "bounced")
    seed_drill(seeded, "drill-1")
    complete_drill(seeded, "drill-1", actual_minutes=200, lots_traced=12, customers_contacted=30)
    seed_drill(seeded, "drill-2", started_on="2026-03-01", lots_in_scope=10, customers_total=20)
    complete_drill(seeded, "drill-2", actual_minutes=300, lots_traced=8, customers_contacted=15)
    seed_drill(seeded, "drill-old", started_on="2025-09-01")
    complete_drill(seeded, "drill-old", actual_minutes=100, lots_traced=12, customers_contacted=30)
    seed_drill(seeded, "drill-future", started_on="2026-10-05")
    seed_exercise(seeded, "ex-1")
    seeded.move("recall_exercise", "ex-1", "running")
    seeded.move("recall_exercise", "ex-1", "completed")
    seed_exercise(
        seeded,
        "ex-2",
        exercised_on="2026-01-15",
        traced_minutes=150,
        lots_total=10,
        lots_traced=7,
        customers_total=8,
        customers_reached=5,
    )
    seeded.move("recall_exercise", "ex-2", "running")
    seeded.move("recall_exercise", "ex-2", "failed")


def test_coverage_score_ranking_and_lag(seeded: SeedStore) -> None:
    _recall_readiness_scenario(seeded)
    report = recall_readiness_report(seeded, TODAY)
    assert report["as_of"] == "2026-09-30"
    assert report["score_formula"] == "max(0, coverage_bp - 50 * days_open)"
    assert report["open_cases"] == 3
    assert report["by_status"] == {"open": 2, "contained": 1}
    cases = {row["code"]: row for row in report["cases"]}  # type: ignore[union-attr]
    assert [row["code"] for row in report["cases"]] == ["recall-3", "recall-2", "recall-1"]  # type: ignore[union-attr]
    first = cases["recall-1"]
    assert first["scope_customers"] == ["cafe", "deli", "grocer"]
    assert (first["scope_count"], first["notified_count"]) == (3, 2)
    assert (first["coverage_bp"], first["acknowledgement_bp"]) == (6667, 3333)
    assert first["unnotified"] == ["grocer"]
    assert first["notified_outside_scope"] == ["hotel"]
    assert first["bounced_count"] == 1
    assert (first["days_open"], first["readiness_score_bp"]) == (10, 6167)
    assert first["lot_units_at_risk"] == 100
    second = cases["recall-2"]
    assert (second["coverage_bp"], second["acknowledgement_bp"]) == (5000, 5000)
    assert second["unnotified"] == ["hotel"]
    assert (second["days_open"], second["readiness_score_bp"]) == (60, 2000)
    third = cases["recall-3"]
    assert third["scope_count"] == 0
    assert third["coverage_bp"] is None
    assert third["readiness_score_bp"] == 0
    assert third["notified_outside_scope"] == ["deli"]
    assert report["scope_customers_total"] == 5
    assert report["unnotified_total"] == 2
    assert report["cases_fully_notified"] == 0
    assert report["cases_without_scope"] == ["recall-3"]
    assert report["worst_case"] == "recall-3"
    assert report["mean_readiness_score_bp"] == 2722
    lag = report["notification_lag_days"]  # type: ignore[assignment]
    assert (lag["count"], lag["total"], lag["mean"], lag["median"]) == (5, 18, 3, 3)
    assert (lag["min"], lag["max"], lag["before_open_count"]) == (-1, 10, 1)


def test_practice_window_pass_rates_and_accuracy(seeded: SeedStore) -> None:
    _recall_readiness_scenario(seeded)
    practice = recall_readiness_report(seeded, TODAY)["practice"]  # type: ignore[assignment]
    assert practice["window_start"] == "2025-10-01"
    drills = practice["drills"]
    assert (drills["finished"], drills["passed"], drills["pass_rate_bp"]) == (2, 1, 5000)
    assert drills["duration_minutes"]["mean"] == 250
    assert drills["duration_minutes"]["median"] == 250
    assert drills["lot_scope_accuracy_bp"] == 9091
    assert drills["customer_scope_accuracy_bp"] == 9000
    exercises = practice["exercises"]
    assert (exercises["finished"], exercises["passed"], exercises["pass_rate_bp"]) == (2, 1, 5000)
    assert exercises["duration_minutes"]["mean"] == 122
    assert exercises["duration_minutes"]["median"] == 122
    assert exercises["lot_scope_accuracy_bp"] == 8750
    assert exercises["customer_scope_accuracy_bp"] == 8235
    assert (practice["combined_finished"], practice["combined_passed"]) == (4, 2)
    assert practice["combined_pass_rate_bp"] == 5000
    assert practice["future_dated"] == 1
    assert practice["last_practice_on"] == "2026-09-10"
    assert practice["days_since_last_practice"] == 20
    assert practice["practice_current"] is True


def test_empty_store(seeded: SeedStore) -> None:
    report = recall_readiness_report(seeded, TODAY)
    assert report["open_cases"] == 0
    assert report["cases"] == []
    assert report["worst_case"] is None
    assert report["mean_readiness_score_bp"] is None
    assert report["notification_lag_days"]["count"] == 0  # type: ignore[index]
    assert report["practice"]["combined_pass_rate_bp"] is None  # type: ignore[index]
    assert report["practice"]["last_practice_on"] is None  # type: ignore[index]
    assert report["practice"]["practice_current"] is False  # type: ignore[index]


def test_cli_smoke(cli_admin: Cli) -> None:
    closure = cli_admin.json("safety", "deviation-closure", "2026-06")
    assert closure["period"] == "2026-06"
    assert closure["incidents"] == 0
    readiness = cli_admin.json("safety", "recall-readiness", on="2026-09-30")
    assert readiness["as_of"] == "2026-09-30"
    assert readiness["open_cases"] == 0
