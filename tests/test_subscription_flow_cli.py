"""Subscription flow through the market CLI command."""

from __future__ import annotations

from conftest import Cli
from test_market import PLAN_DEFAULTS


def test_subscription_flow_command(cli_admin: Cli) -> None:
    market = cli_admin.group("market")
    cli_admin.add("sales", "customer", "flow-deli", name="Flow Deli")
    market.add("subscription-plan", "club-flow", **PLAN_DEFAULTS)
    market.add(
        "subscription",
        "sub-flow",
        customer="flow-deli",
        plan="club-flow",
        started_on="2026-04-02",
        next_box_on="2026-06-20",
        boxes_sent=5,
    )
    market.add(
        "subscription-pause",
        "pause-flow",
        subscription="sub-flow",
        starts_on="2026-06-02",
        ends_on="2026-06-11",
        reason="budget",
    )
    market.add(
        "subscription-credit",
        "credit-flow",
        subscription="sub-flow",
        issued_on="2026-06-03",
        amount_cents=1600,
        reason="damaged_box",
        expires_on="2027-06-03",
    )
    market.add(
        "subscription-box",
        "box-flow",
        subscription="sub-flow",
        packed_on="2026-06-06",
        units=3,
        price_cents=4200,
    )
    market.add(
        "gift-subscription",
        "gift-flow",
        plan="club-flow",
        giver_name="Mia",
        recipient_name="Ned",
        starts_on="2026-06-02",
        expires_on="2026-07-21",
        boxes_total=5,
        boxes_claimed=2,
    )
    report = market.json("subscription-flow", "2026-06")
    assert report["period"] == "2026-06"
    assert report["pauses"]["pause_days"] == 10
    assert report["pauses"]["by_reason"]["budget"]["share_bp"] == 10000
    assert report["credits"]["issued_cents"] == 1600
    assert report["credits"]["closing_cents"] == 1600
    assert report["credits"]["reconciles"] is True
    assert report["cadence"]["overdue_codes"] == ["sub-flow"]
    assert report["cadence"]["overdue_days"]["total"] == 10
    assert report["boxes"]["packed"] == 1
    assert report["boxes"]["value_cents"] == 4200
    assert report["gifts"]["claim_pace_bp"] == 4000
    assert report["gifts"]["unclaimed_boxes_open"] == 3
    assert report["gifts"]["unclaimed_value_cents"] == 13500
    assert report["previous"]["period"] == "2026-05"
    assert report["gaps"]["cancelled_on"] is None


def test_subscription_flow_command_refuses_bad_period(cli_admin: Cli) -> None:
    result = cli_admin.run("market", "subscription-flow", "2026-13", json_output=True)
    assert result.code != 0
    assert "invalid_period" in result.out + result.err
