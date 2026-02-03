"""Subscription flow through the market CLI command."""

from __future__ import annotations

from conftest import Cli
from test_market import PLAN_DEFAULTS


def test_subscription_flow_command(cli_admin: Cli) -> None:
    market = cli_admin.group("market")
    cli_admin.add("sales", "customer", "deli", name="Deli Co")
    market.add("subscription-plan", "club-monthly", **PLAN_DEFAULTS)
    market.add(
        "subscription",
        "sub-1",
        customer="deli",
        plan="club-monthly",
        started_on="2026-04-01",
        next_box_on="2026-06-20",
        boxes_sent=5,
    )
    market.add(
        "subscription-pause",
        "pause-1",
        subscription="sub-1",
        starts_on="2026-06-01",
        ends_on="2026-06-10",
        reason="budget",
    )
    market.add(
        "subscription-credit",
        "credit-1",
        subscription="sub-1",
        issued_on="2026-06-02",
        amount_cents=1500,
        reason="damaged_box",
        expires_on="2027-06-02",
    )
    market.add(
        "subscription-box",
        "box-1",
        subscription="sub-1",
        packed_on="2026-06-05",
        units=4,
        price_cents=4500,
    )
    market.add(
        "gift-subscription",
        "gift-1",
        plan="club-monthly",
        giver_name="Ana",
        recipient_name="Ben",
        starts_on="2026-06-01",
        expires_on="2026-07-20",
        boxes_total=6,
        boxes_claimed=2,
    )
    report = market.json("subscription-flow", "2026-06")
    assert report["period"] == "2026-06"
    assert report["pauses"]["pause_days"] == 10
    assert report["pauses"]["by_reason"]["budget"]["share_bp"] == 10000
    assert report["credits"]["issued_cents"] == 1500
    assert report["credits"]["closing_cents"] == 1500
    assert report["credits"]["reconciles"] is True
    assert report["cadence"]["overdue_codes"] == ["sub-1"]
    assert report["cadence"]["overdue_days"]["total"] == 10
    assert report["boxes"]["packed"] == 1
    assert report["boxes"]["value_cents"] == 4500
    assert report["gifts"]["claim_pace_bp"] == 3333
    assert report["gifts"]["unclaimed_boxes_open"] == 4
    assert report["gifts"]["unclaimed_value_cents"] == 18000
    assert report["previous"]["period"] == "2026-05"
    assert report["gaps"]["cancelled_on"] is None


def test_subscription_flow_command_refuses_bad_period(cli_admin: Cli) -> None:
    result = cli_admin.run("market", "subscription-flow", "2026-13", json_output=True)
    assert result.code != 0
    assert "invalid_period" in result.out + result.err
