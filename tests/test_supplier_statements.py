"""Supplier pricing depth: schedules, levies, forecasts, statements, renewals."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, Cli, SeedStore, add_active_supplier, make, refuses, seeder
from test_suppliers import seed_contract, seed_supplier

from creamline.domain_supplier_reports import supplier_statement_report
from creamline.domain_supplier_statements import price_schedule_report
from creamline.store import Store


def ensure_hill(store: Store) -> None:
    if store.find("supplier", "hill-farm") is None:
        seed_supplier(store)


def ensure_hill_contract(store: Store) -> None:
    if store.find("contract", "hill-2026") is None:
        seed_contract(store)


seed_schedule = seeder(
    "price_schedule",
    {
        "supplier": "hill-farm",
        "effective_from": "2026-01-01",
        "effective_to": "2026-06-30",
        "base_price_cents_per_litre": 42,
        "seasonal_adjustment_bp": 150,
    },
    code="sched-h1",
    needs=(ensure_hill,),
)
seed_levy = seeder(
    "transport_levy",
    {
        "supplier": "hill-farm",
        "period": "2026-06",
        "distance_km": 25,
        "loads": 12,
        "rate_cents_per_load_km": 3,
        "amount_cents": 900,
    },
    code="levy-1",
    needs=(ensure_hill,),
)
seed_forecast = seeder(
    "payment_forecast",
    {
        "supplier": "hill-farm",
        "period": "2026-06",
        "forecast_volume_ml": 4_000_000,
        "price_cents_per_litre": 44,
        "forecast_cents": 176_000,
        "basis": "trailing_3m",
    },
    code="fc-1",
    needs=(ensure_hill,),
)
seed_statement = seeder(
    "supplier_statement",
    {
        "supplier": "hill-farm",
        "period": "2026-06",
        "opening_cents": 1000,
        "gross_cents": 184_800,
        "deductions_cents": 1500,
        "bonuses_cents": 4200,
        "levies_cents": 900,
        "paid_cents": 180_000,
        "closing_cents": 7600,
    },
    code="stmt-1",
    needs=(ensure_hill,),
)
seed_renewal = seeder(
    "contract_renewal",
    {
        "contract": "hill-2026",
        "supplier": "hill-farm",
        "proposed_starts_on": "2027-01-01",
        "proposed_ends_on": "2027-12-31",
        "price_change_bp": 250,
    },
    code="renew-1",
    needs=(ensure_hill_contract,),
)


def test_schedule_window_bounds_and_overlap_on_approval(seeded: SeedStore) -> None:
    with refuses("price_schedule_window"):
        seed_schedule(seeded, "sched-bad", effective_from="2026-07-01")
    with refuses("out_of_range"):
        seed_schedule(seeded, "sched-hot", seasonal_adjustment_bp=6000)
    seed_schedule(seeded)
    seeded.transition("price_schedule", "sched-h1", "approved", ADMIN)
    # A draft successor may be prepared alongside the approved schedule.
    seed_schedule(seeded, "sched-next", effective_from="2026-06-01", effective_to="2026-12-31")
    with refuses("price_schedule_overlap"):
        seeded.transition("price_schedule", "sched-next", "approved", ADMIN)
    seeded.transition("price_schedule", "sched-h1", "superseded", ADMIN)
    approved = seeded.transition("price_schedule", "sched-next", "approved", ADMIN)
    assert approved["status"] == "approved"
    seed_schedule(seeded, "sched-2027", effective_from="2027-01-01", effective_to="2027-06-30")
    seeded.transition("price_schedule", "sched-2027", "approved", ADMIN)
    with refuses("price_schedule_overlap"):
        seeded.update("price_schedule", "sched-2027", effective_from="2026-12-15")


def test_levy_amount_and_period_refusals(seeded: SeedStore) -> None:
    levy = seed_levy(seeded)
    assert levy["status"] == "assessed" and levy["amount_cents"] == 900
    with refuses("transport_levy_unreconciled"):
        seed_levy(seeded, "levy-bad", amount_cents=901)
    with refuses("invalid_period"):
        seed_levy(seeded, "levy-period", period="2026-13")


def test_forecast_amount_rounding_and_uniqueness(seeded: SeedStore) -> None:
    forecast = seed_forecast(seeded)
    assert forecast["forecast_cents"] == 176_000
    with refuses("payment_forecast_unreconciled"):
        seed_forecast(seeded, "fc-bad", basis="contract", forecast_cents=176_001)
    with refuses("payment_forecast_duplicate"):
        seed_forecast(seeded, "fc-again")
    seed_forecast(seeded, "fc-contract", basis="contract")
    # 1500ml at 41c/litre is 61.5c, rounded half up to 62.
    small = seed_forecast(
        seeded,
        "fc-small",
        basis="declared",
        forecast_volume_ml=1500,
        price_cents_per_litre=41,
        forecast_cents=62,
    )
    assert small["forecast_cents"] == 62
    with refuses("payment_forecast_unreconciled"):
        seeded.update("payment_forecast", "fc-small", forecast_cents=61)
    seeded.transition("payment_forecast", "fc-1", "void", ADMIN)
    assert seed_forecast(seeded, "fc-revised")["status"] == "recorded"


def test_statement_closing_and_live_uniqueness(seeded: SeedStore) -> None:
    statement = seed_statement(seeded)
    assert statement["closing_cents"] == 7600
    with refuses("supplier_statement_unreconciled"):
        seed_statement(seeded, "stmt-bad", period="2026-07", closing_cents=7601)
    with refuses("supplier_statement_duplicate"):
        seed_statement(seeded, "stmt-again")
    with refuses("invalid_period"):
        seed_statement(seeded, "stmt-period", period="2026-6")
    seeded.transition("supplier_statement", "stmt-1", "void", ADMIN)
    assert seed_statement(seeded, "stmt-reissued")["status"] == "draft"


def test_renewal_window_supplier_term_and_uniqueness(seeded: SeedStore) -> None:
    renewal = seed_renewal(seeded)
    assert renewal["status"] == "proposed" and renewal["price_change_bp"] == 250
    with refuses("contract_renewal_duplicate"):
        seed_renewal(seeded, "renew-again")
    with refuses("contract_renewal_window"):
        seed_renewal(seeded, "renew-window", proposed_starts_on="2028-01-01")
    with refuses("contract_renewal_before_contract_end"):
        seed_renewal(seeded, "renew-early", proposed_starts_on="2026-12-31")
    seed_supplier(seeded, "vale-farm")
    with refuses("contract_renewal_supplier_mismatch"):
        seed_renewal(seeded, "renew-vale", supplier="vale-farm")
    seeded.transition("contract_renewal", "renew-1", "declined", ADMIN)
    assert seed_renewal(seeded, "renew-second")["status"] == "proposed"


def test_price_schedule_report_current_expiring_missing(seeded: SeedStore) -> None:
    seed_schedule(seeded)
    seeded.transition("price_schedule", "sched-h1", "approved", ADMIN)
    seed_schedule(seeded, "sched-july", effective_from="2026-07-01", effective_to="2026-07-10")
    seeded.transition("price_schedule", "sched-july", "approved", ADMIN)
    seed_supplier(seeded, "vale-farm")
    seed_schedule(
        seeded,
        "sched-vale",
        supplier="vale-farm",
        effective_to="2026-12-31",
        seasonal_adjustment_bp=-50,
    )
    seeded.transition("price_schedule", "sched-vale", "approved", ADMIN)
    seed_supplier(seeded, "moor-farm")
    seed_schedule(seeded, "sched-moor-draft", supplier="moor-farm")
    report = price_schedule_report(seeded, date(2026, 6, 15))
    assert report["as_of"] == "2026-06-15" and report["current_count"] == 2
    assert [row["supplier"] for row in report["current"]] == ["hill-farm", "vale-farm"]
    assert report["current"][0]["base_price_cents_per_litre"] == 42
    assert report["current"][0]["seasonal_adjustment_bp"] == 150
    assert [(row["schedule"], row["days_left"]) for row in report["expiring"]] == [
        ("sched-h1", 15),
        ("sched-july", 25),
    ]
    assert report["active_without_schedule"] == ["moor-farm"]
    assert report["seasonal_min_bp"] == -50 and report["seasonal_max_bp"] == 150
    assert report["seasonal_mean_bp"] == 50


def test_supplier_statement_report_reconciliation(seeded: SeedStore) -> None:
    seed_statement(seeded)
    make(
        seeded,
        "milk_payment_run",
        "pay-2026-06",
        period="2026-06",
        run_on="2026-07-05",
        total_cents=187_500,
    )
    make(
        seeded,
        "supplier_payment_line",
        "line-1",
        run="pay-2026-06",
        supplier="hill-farm",
        loads=12,
        volume_ml=4_200_000,
        gross_cents=184_800,
        deductions_cents=1500,
        bonus_cents=4200,
        net_cents=187_500,
    )
    seed_levy(seeded)
    seed_levy(seeded, "levy-2", loads=4, amount_cents=300)
    seeded.transition("transport_levy", "levy-2", "applied", ADMIN)
    seed_forecast(seeded)
    seed_supplier(seeded, "vale-farm")
    seed_statement(
        seeded,
        "stmt-vale",
        supplier="vale-farm",
        opening_cents=0,
        gross_cents=50_000,
        deductions_cents=0,
        bonuses_cents=0,
        levies_cents=0,
        paid_cents=50_000,
        closing_cents=0,
    )
    report = supplier_statement_report(seeded, "2026-06")
    assert report["statement_count"] == 2
    hill, vale = report["statements"]
    assert hill["gross_variance_cents"] == 0 and hill["line_net_cents"] == 187_500
    assert hill["levy_total_cents"] == 1200 and hill["levies_variance_cents"] == -300
    forecast = hill["forecasts"][0]
    assert forecast["variance_cents"] == 11_500 and forecast["variance_bp"] == 653
    assert forecast["actual_volume_ml"] == 4_200_000
    assert forecast["volume_variance_bp"] == 500
    assert vale["line_gross_cents"] == 0 and vale["gross_variance_cents"] == 50_000
    assert report["gross_cents"] == 234_800 and report["gross_variance_cents"] == 50_000
    assert report["closing_cents"] == 7600 and report["forecast_cents"] == 176_000
    assert report["forecast_variance_bp"] == 653
    seeded.transition("supplier_statement", "stmt-vale", "void", ADMIN)
    assert supplier_statement_report(seeded, "2026-06")["statement_count"] == 1


def test_price_schedule_and_statement_commands_through_cli(cli: Cli) -> None:
    cli.add_actor()
    add_active_supplier(cli)
    cli.add(
        "suppliers",
        "price-schedule",
        "sched-1",
        supplier="hill-farm",
        effective_from="2026-01-01",
        effective_to="2026-06-30",
        base_price_cents_per_litre=42,
        seasonal_adjustment_bp=150,
    )
    cli.ok("suppliers", "price-schedule", "transition", "sched-1", "approved")
    schedules = cli.json("suppliers", "price-schedules", on="2026-06-15")
    assert schedules["current_count"] == 1 and schedules["active_without_schedule"] == []
    assert schedules["expiring"][0]["days_left"] == 15
    cli.add(
        "suppliers",
        "supplier-statement",
        "stmt-1",
        supplier="hill-farm",
        period="2026-06",
        opening_cents=1000,
        gross_cents=184_800,
        deductions_cents=1500,
        bonuses_cents=4200,
        levies_cents=900,
        paid_cents=180_000,
        closing_cents=7600,
    )
    statements = cli.json("suppliers", "supplier-statements", "2026-06")
    assert statements["statement_count"] == 1 and statements["closing_cents"] == 7600
    assert statements["statements"][0]["gross_variance_cents"] == 184_800
