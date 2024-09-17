"""Market area: stall sales totals, subscription cadence, send-box."""

from __future__ import annotations

from datetime import date

from conftest import MAKER, Cli, SeedStore, refuses, seed, seeder

from creamline.domain_market import market_summary, send_box, subscriptions_due

seed_stall = seeder(
    "market_stall",
    {
        "name": "Saturday Market",
        "location": "north square",
        "market_day": "saturday",
        "pitch_fee_cents": 2500,
    },
    code="stall-1",
)


seed_sale = seeder(
    "market_sale",
    {
        "stall": "stall-1",
        "sold_on": "2026-06-06",
        "product_name": "Cheddar 500g",
        "units": 12,
        "unit_price_cents": 900,
        "payment_method": "card",
    },
)


def seed_subscription(seeded: SeedStore, code: str = "sub-1", **overrides: object) -> None:
    if seeded.find("customer", "deli") is None:
        seeded.make("customer", "deli", name="Deli Co")
    if seeded.find("subscription_plan", "club-monthly") is None:
        seeded.make(
            "subscription_plan",
            "club-monthly",
            name="Monthly Club",
            price_cents=4500,
            interval_days=30,
            units_per_box=4,
        )
    seed(
        seeded,
        "subscription",
        code,
        {
            "customer": "deli",
            "plan": "club-monthly",
            "started_on": "2026-06-01",
            "next_box_on": "2026-06-01",
        },
        overrides,
    )


def test_market_sales_totals_exclude_voided(seeded: SeedStore) -> None:
    seed_stall(seeded)
    seed_sale(seeded, "sale-1")
    seed_sale(seeded, "sale-2", units=3, payment_method="cash")
    seed_sale(seeded, "sale-3", units=100)
    seeded.move("market_sale", "sale-3", "void")
    summary = market_summary(seeded, date(2026, 6, 7))
    assert summary["market_sales_cents"] == 12 * 900 + 3 * 900
    assert summary["sales_by_method_cents"] == {"card": 10_800, "cash": 2_700}
    assert summary["sales_by_stall_cents"] == {"stall-1": 13_500}


def test_send_box_advances_cadence_from_schedule(seeded: SeedStore) -> None:
    seed_subscription(seeded)
    box = send_box(seeded, "sub-1", MAKER, date(2026, 6, 3))  # packed late
    assert box["code"] == "sub-1-box-1"
    assert box["units"] == 4
    assert box["price_cents"] == 4500
    subscription = seeded.get("subscription", "sub-1")
    assert subscription["boxes_sent"] == 1
    # Cadence from the scheduled 2026-06-01, not the late packing date.
    assert subscription["next_box_on"] == "2026-07-01"
    with refuses("box_not_due"):
        send_box(seeded, "sub-1", MAKER, date(2026, 6, 15))
    assert seeded.get("subscription", "sub-1")["boxes_sent"] == 1


def test_paused_subscription_sends_nothing(seeded: SeedStore) -> None:
    seed_subscription(seeded)
    seeded.move("subscription", "sub-1", "paused")
    with refuses("subscription_not_active"):
        send_box(seeded, "sub-1", MAKER, date(2026, 6, 1))
    assert subscriptions_due(seeded, date(2026, 6, 1)) == []
    seeded.move("subscription", "sub-1", "active")
    due = subscriptions_due(seeded, date(2026, 6, 1))
    assert [row["code"] for row in due] == ["sub-1"]


def test_market_cli(cli_admin: Cli) -> None:
    market_cli = cli_admin.group("market")
    cli_admin.add("sales", "customer", "deli", name="Deli Co")
    market_cli.add(
        "subscription-plan",
        "club-monthly",
        name="Monthly Club",
        price_cents=4500,
        interval_days=30,
        units_per_box=4,
    )
    today = date.today().isoformat()
    market_cli.add(
        "subscription",
        "sub-1",
        customer="deli",
        plan="club-monthly",
        started_on=today,
        next_box_on=today,
    )
    due = market_cli.json("subscriptions-due", "--on", today)
    assert due["count"] == 1
    sent = market_cli.json("send-box", "sub-1", "--on", today, actor=MAKER)
    assert sent["box"] == "sub-1-box-1"
    assert sent["boxes_sent"] == 1
    summary = market_cli.json("summary")
    assert summary["box_revenue_cents"] == 4500
    assert summary["subscriptions_due_count"] == 0


def test_subscription_retention_churn_and_revenue(seeded: SeedStore) -> None:
    seed_subscription(seeded, "sub-1")
    seed_subscription(seeded, "sub-2", started_on="2026-05-01")
    seed_subscription(seeded, "sub-3", started_on="2026-05-15")
    seeded.move("subscription", "sub-2", "cancelled")
    seeded.move("subscription", "sub-3", "paused")
    seeded.update("subscription", "sub-1", {"boxes_sent": 5}, "mia")
    from creamline.domain_market import subscription_retention

    report = subscription_retention(seeded, date(2026, 6, 20))
    assert report["by_status"] == {"active": 1, "cancelled": 1, "paused": 1}
    assert report["churn_bp"] == 10_000 // 3
    # One active monthly plan at 4500 cents per 30 days.
    assert report["monthly_revenue_cents"] == 4500
    assert report["boxes_sent_total"] == 5
    assert report["average_boxes_per_active_tenths"] == 50
    assert report["cohorts_by_start_month"] == {"2026-05": 2, "2026-06": 1}
