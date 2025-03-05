"""Finance ageing: dunning ladder, promises, write-offs, holds, buckets."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses, seed_customer, seeder
from test_sales import seed_invoice

from creamline.domain_ageing_reports import ageing_report, collections_report, credit_holds_report
from creamline.domain_finance_ageing import build_ageing_snapshot

seed_notice = seeder(
    "dunning_notice",
    {"invoice": "inv-1", "sent_on": "2026-06-10", "level": 1, "channel": "email"},
    code="dun-1",
)
seed_promise = seeder(
    "payment_promise",
    {"invoice": "inv-1", "promised_on": "2026-06-20", "amount_cents": 4_000},
    code="prom-1",
)
seed_write_off = seeder(
    "bad_debt_write_off",
    {"invoice": "inv-1", "proposed_on": "2026-07-01", "amount_cents": 5_000, "reason": "insolvent"},
    code="wo-1",
)
seed_hold = seeder(
    "credit_hold",
    {"customer": "deli", "placed_on": "2026-06-16", "reason": "overdue"},
    code="hold-1",
)


def _invoice(seeded: SeedStore, code: str = "inv-1", **overrides: object) -> None:
    if seeded.find("customer", "deli") is None:
        seed_customer(seeded)
    defaults: dict[str, object] = {
        "issued_on": "2026-06-01",
        "due_on": "2026-06-15",
        "amount_cents": 10_000,
    }
    seed_invoice(seeded, code, **{**defaults, **overrides})


def test_dunning_ladder_climbs_one_level_at_a_time(seeded: SeedStore) -> None:
    _invoice(seeded)
    with refuses("dunning_level_sequence"):
        seed_notice(seeded, level=2, sent_on="2026-06-16")
    with refuses("dunning_fee_at_level_one"):
        seed_notice(seeded, fee_cents=500)
    seed_notice(seeded)
    with refuses("dunning_before_due"):
        seed_notice(seeded, "dun-2", level=2, sent_on="2026-06-14")
    seed_notice(seeded, "dun-2", level=2, sent_on="2026-06-16", fee_cents=500, channel="post")
    seeded.move("invoice", "inv-1", "void")
    with refuses("dunning_invoice_not_open"):
        seed_notice(seeded, "dun-3", level=3, sent_on="2026-06-20")


def test_promise_bounded_by_outstanding_and_single_live(seeded: SeedStore) -> None:
    _invoice(seeded, paid_cents=6_000)
    seeded.move("invoice", "inv-1", "part_paid")
    with refuses("promise_exceeds_outstanding"):
        seed_promise(seeded, amount_cents=4_001)
    with refuses("promise_before_issue"):
        seed_promise(seeded, promised_on="2026-05-31")
    seed_promise(seeded)
    with refuses("promise_already_live"):
        seed_promise(seeded, "prom-2")
    seeded.move("payment_promise", "prom-1", "broken")
    seed_promise(seeded, "prom-2", promised_on="2026-06-25", amount_cents=2_000)
    report = collections_report(seeded, "2026-06")
    assert report["promises_broken"] == 1
    assert report["live_promised_cents"] == 2_000


def test_write_off_needs_overdue_and_second_actor(seeded: SeedStore) -> None:
    _invoice(seeded)
    with refuses("write_off_not_overdue"):
        seed_write_off(seeded)
    seeded.move("invoice", "inv-1", "overdue")
    with refuses("write_off_exceeds_outstanding"):
        seed_write_off(seeded, amount_cents=10_001)
    seed_write_off(seeded)
    with refuses("write_off_already_proposed"):
        seed_write_off(seeded, "wo-2")
    with refuses("segregation_of_duties"):
        seeded.move("bad_debt_write_off", "wo-1", "approved", actor=MAKER)
    seeded.move("bad_debt_write_off", "wo-1", "approved", actor=ADMIN)
    seeded.move("bad_debt_write_off", "wo-1", "recovered", actor=ADMIN)
    report = collections_report(seeded, "2026-07")
    assert report["approved_write_off_cents"] == 5_000
    assert report["write_offs_by_reason"] == {"insolvent": 1}


def test_credit_hold_release_blocked_by_overdue(seeded: SeedStore) -> None:
    _invoice(seeded)
    seeded.move("invoice", "inv-1", "overdue")
    seed_hold(seeded, overdue_cents_at_placement=10_000)
    with refuses("credit_hold_already_active"):
        seed_hold(seeded, "hold-2")
    with refuses("credit_hold_release_overdue"):
        seeded.move("credit_hold", "hold-1", "released", actor=ADMIN)
    report = credit_holds_report(seeded, date(2026, 6, 30))
    assert report["active_holds"] == 1
    assert report["holds"][0]["overdue_cents"] == 10_000  # type: ignore[index]
    assert report["holds"][0]["days_on_hold"] == 14  # type: ignore[index]
    seeded.move("invoice", "inv-1", "void")
    seeded.move("credit_hold", "hold-1", "released", actor=ADMIN)
    assert credit_holds_report(seeded, date(2026, 6, 30))["active_holds"] == 0


def test_ageing_buckets_by_due_date(seeded: SeedStore) -> None:
    _invoice(seeded, "inv-current", issued_on="2026-06-20", due_on="2026-07-05", amount_cents=3_000)
    _invoice(seeded, "inv-1", amount_cents=10_000, paid_cents=2_500)
    _invoice(seeded, "inv-45", issued_on="2026-04-01", due_on="2026-04-15", amount_cents=4_000)
    _invoice(seeded, "inv-75", issued_on="2026-03-01", due_on="2026-03-15", amount_cents=2_000)
    _invoice(seeded, "inv-120", issued_on="2026-01-15", due_on="2026-01-30", amount_cents=1_000)
    _invoice(seeded, "inv-future", issued_on="2026-07-01", due_on="2026-07-15", amount_cents=9_000)
    report = ageing_report(seeded, date(2026, 6, 30))
    assert report["current_cents"] == 3_000
    assert report["days_1_30_cents"] == 7_500
    assert report["days_31_60_cents"] == 0
    assert report["days_61_90_cents"] == 4_000
    assert report["over_90_cents"] == 3_000
    assert report["total_cents"] == 17_500
    assert report["open_invoices"] == 5
    assert report["by_customer"][0]["overdue_cents"] == 14_500  # type: ignore[index]


def test_snapshot_builder_and_sum_guard(seeded: SeedStore) -> None:
    _invoice(seeded)
    built = build_ageing_snapshot(seeded, date(2026, 6, 30), MAKER)
    assert built["snapshot"] == "ageing-2026-06-30"
    assert built["days_1_30_cents"] == 10_000
    assert built["total_cents"] == 10_000
    with refuses("ageing_snapshot_exists"):
        build_ageing_snapshot(seeded, date(2026, 6, 30), MAKER)
    seeded.move("ageing_snapshot", "ageing-2026-06-30", "void")
    rebuilt = build_ageing_snapshot(seeded, date(2026, 6, 30), MAKER)
    assert rebuilt["snapshot"] == "ageing-2026-06-30-2"
    with refuses("ageing_buckets_do_not_sum"):
        seeded.make(
            "ageing_snapshot", "snap-bad", as_of="2026-07-31", current_cents=100, total_cents=200
        )


def test_collections_report_counts_ladder(seeded: SeedStore) -> None:
    _invoice(seeded)
    seed_notice(seeded)
    seed_notice(seeded, "dun-2", level=2, sent_on="2026-06-16", fee_cents=500, channel="phone")
    seed_promise(seeded)
    seeded.move("payment_promise", "prom-1", "kept")
    report = collections_report(seeded, "2026-06")
    assert report["notices_sent"] == 2
    assert report["notices_by_level"] == {"1": 1, "2": 1}
    assert report["fees_charged_cents"] == 500
    assert report["promise_kept_bp"] == 10_000


def test_ageing_cli(cli_admin: Cli) -> None:
    cli_admin.group("sales").add("customer", "deli", name="Deli Co")
    cli_admin.group("sales").add(
        "invoice",
        "inv-1",
        customer="deli",
        issued_on="2026-06-01",
        due_on="2026-06-15",
        amount_cents=10_000,
    )
    finance = cli_admin.group("finance")
    finance.add(
        "dunning-notice",
        "dun-1",
        invoice="inv-1",
        sent_on="2026-06-10",
        level=1,
        channel="email",
    )
    built = finance.json("build-ageing-snapshot", "--on", "2026-06-30")
    assert built["total_cents"] == 10_000
    history = finance.json("ageing-history", "2026-06")
    assert history["snapshot_count"] == 1
    collections = finance.json("collections", "2026-06")
    assert collections["notices_sent"] == 1
    holds = finance.json("credit-holds")
    assert holds["active_holds"] == 0
