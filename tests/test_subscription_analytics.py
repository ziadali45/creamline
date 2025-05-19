"""Subscription cohort retention: exact figures, window, empty store, CLI."""

from __future__ import annotations

from datetime import date

from conftest import Cli, SeedStore
from test_fulfilment import seed_churn
from test_market import PLAN_DEFAULTS, seed_subscription
from test_market_club import seed_pause, seed_subscription_box

from creamline.domain_subscription_analytics import cohort_retention_report


def _cohort_members(seeded: SeedStore) -> None:
    seed_subscription(seeded, "sub-a1", started_on="2026-04-01")
    seed_subscription(seeded, "sub-a2", started_on="2026-04-10")
    seed_subscription(seeded, "sub-a3", started_on="2026-04-20")
    seed_subscription(seeded, "sub-b1", started_on="2026-05-01")
    seed_subscription(seeded, "sub-b2", started_on="2026-05-02")
    seed_subscription(seeded, "sub-b3", started_on="2026-05-03")
    seed_pause(seeded, "pause-a3", subscription="sub-a3", ends_on="2026-06-30")
    seed_pause(
        seeded, "pause-b1", subscription="sub-b1", starts_on="2026-06-01", ends_on="2026-06-14"
    )
    seed_pause(
        seeded, "pause-b3", subscription="sub-b3", starts_on="2026-05-10", ends_on="2026-05-31"
    )
    seeded.move("subscription", "sub-a3", "paused")
    for code, surveyed, reason in (
        ("sub-a2", "2026-06-09", "price"),
        ("sub-b2", "2026-05-22", "delivery"),
        ("sub-b3", "2026-06-12", "price"),
    ):
        seeded.move("subscription", code, "cancelled")
        seed_churn(seeded, f"churn-{code}", subscription=code, surveyed_on=surveyed, reason=reason)
    seed_subscription_box(seeded, "box-a1", subscription="sub-a1", packed_on="2026-04-05")
    seed_subscription_box(seeded, "box-a1b", subscription="sub-a1", packed_on="2026-05-05")
    seed_subscription_box(seeded, "box-a2", subscription="sub-a2", packed_on="2026-04-15")
    seed_subscription_box(seeded, "box-b1", subscription="sub-b1", packed_on="2026-05-06")


def test_cohort_retention_exact_figures(seeded: SeedStore) -> None:
    _cohort_members(seeded)
    report = cohort_retention_report(seeded, date(2026, 7, 15))
    april, may = report["cohorts"]  # type: ignore[union-attr]
    assert april == {
        "cohort": "2026-04",
        "members": 3,
        "active": 1,
        "paused": 1,
        "cancelled": 1,
        "retention_bp": 6667,
        "boxes_per_member_tenths": 10,
        "revenue_per_member_cents": 4500,
        "median_cancelled_lifetime_days": 60,
        "churn_reasons": {"price": 1},
    }
    assert may == {
        "cohort": "2026-05",
        "members": 3,
        "active": 1,
        "paused": 0,
        "cancelled": 2,
        "retention_bp": 3333,
        "boxes_per_member_tenths": 3,
        "revenue_per_member_cents": 1500,
        "median_cancelled_lifetime_days": 30,
        "churn_reasons": {"delivery": 1, "price": 1},
    }
    assert report["members_before_shown_cohorts"] == 0
    assert report["paused_members"] == 3
    assert report["paused_then_cancelled"] == 1
    assert report["paused_still_member"] == 2
    assert report["pause_to_cancel_bp"] == 3333
    churn = {row["month"]: row for row in report["monthly_churn"]}  # type: ignore[union-attr]
    assert list(churn) == ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
    assert churn["2026-01"]["churn_bp"] is None
    assert churn["2026-05"] == {
        "month": "2026-05",
        "members_at_start": 3,
        "cancelled_in_month": 1,
        "churn_bp": 3333,
        "new_starts": 3,
    }
    assert churn["2026-06"] == {
        "month": "2026-06",
        "members_at_start": 5,
        "cancelled_in_month": 2,
        "churn_bp": 4000,
        "new_starts": 0,
    }
    assert "surveyed_on" in str(report["cancelled_on_basis"])


def test_cohort_window_keeps_last_twelve_months(seeded: SeedStore) -> None:
    for index in range(13):
        month = f"{2025 + index // 12:04d}-{index % 12 + 1:02d}"
        seed_subscription(seeded, f"sub-{index}", started_on=f"{month}-15")
    report = cohort_retention_report(seeded, date(2026, 2, 1))
    cohorts = report["cohorts"]  # type: ignore[assignment]
    assert len(cohorts) == 12  # type: ignore[arg-type]
    assert cohorts[0]["cohort"] == "2025-02"  # type: ignore[index]
    assert cohorts[-1]["cohort"] == "2026-01"  # type: ignore[index]
    assert report["members_before_shown_cohorts"] == 1


def test_cohort_report_empty_store(seeded: SeedStore) -> None:
    report = cohort_retention_report(seeded, date(2026, 7, 15))
    assert report["cohorts"] == []
    assert report["paused_members"] == 0
    assert report["pause_to_cancel_bp"] is None
    assert len(report["monthly_churn"]) == 6  # type: ignore[arg-type]


def test_analytics_commands_through_cli(cli_admin: Cli) -> None:
    market = cli_admin.group("market")
    cli_admin.add("sales", "customer", "deli", name="Deli Co")
    market.add("subscription-plan", "club-monthly", **PLAN_DEFAULTS)
    market.add(
        "subscription",
        "sub-1",
        customer="deli",
        plan="club-monthly",
        started_on="2026-06-01",
        next_box_on="2026-06-01",
    )
    market.add(
        "subscription-box",
        "box-1",
        subscription="sub-1",
        packed_on="2026-06-05",
        units=4,
        price_cents=4500,
    )
    cohort = market.json("cohort-retention", on="2026-07-15")
    assert cohort["cohorts"][0]["cohort"] == "2026-06"
    assert cohort["cohorts"][0]["members"] == 1
    margin = market.json("box-margin", "2026-06")
    assert margin["boxes"] == 1
    assert margin["boxes_not_fully_valued"] == 1
    assert margin["margin_distribution"]["count"] == 0
