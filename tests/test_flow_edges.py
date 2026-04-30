"""Flow edges: empty periods state zeroes and None shares."""

from __future__ import annotations

from conftest import SeedStore, section

from creamline.domain_commercial_flow import commercial_flow_report
from creamline.domain_recovery_flow import recovery_flow_report
from creamline.domain_retail_flow import retail_flow_report
from creamline.domain_safety_flow import safety_flow_report
from creamline.domain_visitor_flow import visitor_flow_report
from creamline.domain_workshop_flow import workshop_flow_report


def test_commercial_empty_period(seeded: SeedStore) -> None:
    commercial_empty_result = commercial_flow_report(seeded, "2026-06")
    quotations = section(commercial_empty_result, "quotations")
    assert quotations["quotations"] == 0
    assert quotations["value_cents"] == 0
    assert quotations["acceptance_bp"] is None
    assert quotations["value_distribution_cents"]["mean"] is None
    assert quotations["expiring_codes"] == []
    prices = section(commercial_empty_result, "prices_discounts")
    assert prices["prices"] == 0
    assert prices["discounts"] == 0
    assert prices["active_discount_codes"] == []
    terms = section(commercial_empty_result, "terms_targets")
    assert terms["terms"] == 0
    assert terms["targets"] == 0
    assert terms["target_cents"] == 0
    previous = section(commercial_empty_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["quotations_delta"] == 0


def test_recovery_empty_period(seeded: SeedStore) -> None:
    recovery_empty_result = recovery_flow_report(seeded, "2026-06")
    invoices = section(recovery_empty_result, "invoices")
    assert invoices["invoices"] == 0
    assert invoices["paid_share_bp"] is None
    assert invoices["largest_invoice"] is None
    payments = section(recovery_empty_result, "payments")
    assert payments["payments"] == 0
    assert payments["late_payments"] == 0
    dunning = section(recovery_empty_result, "dunning")
    assert dunning["notices"] == 0
    assert dunning["highest_level"] == 0
    cohort = section(recovery_empty_result, "cohort")
    assert cohort["open_invoices"] == 0
    assert cohort["top_customer"] is None
    assert cohort["dso_proxy_days"] is None


def test_retail_empty_period(seeded: SeedStore) -> None:
    retail_empty_result = retail_flow_report(seeded, "2026-06")
    loyalty = section(retail_empty_result, "loyalty")
    assert loyalty["members_joined"] == 0
    assert loyalty["points_earned"] == 0
    assert loyalty["points_per_100_cents_x100"] is None
    cards = section(retail_empty_result, "gift_cards")
    assert cards["cards_sold"] == 0
    assert cards["redeemed_share_bp"] is None
    promotions = section(retail_empty_result, "promotions")
    assert promotions["promotions"] == 0
    tills = section(retail_empty_result, "tills_wastage")
    assert tills["tills"] == 0
    assert tills["variance_cents"] == 0
    assert tills["wastage_value_cents"] == 0


def test_visitor_empty_period(seeded: SeedStore) -> None:
    visitor_empty_result = visitor_flow_report(seeded, "2026-06")
    tours = section(visitor_empty_result, "tours")
    assert tours["bookings"] == 0
    assert tours["attendance_bp"] is None
    assert tours["revenue_cents"] == 0
    tastings = section(visitor_empty_result, "tastings_passes")
    assert tastings["sessions"] == 0
    assert tastings["fill_bp"] is None
    events = section(visitor_empty_result, "events_feedback")
    assert events["events"] == 0
    assert events["mean_rating_x100"] is None
    assert events["would_return_bp"] is None
    cycle = section(visitor_empty_result, "cycle")
    assert cycle["visitors"] == 0


def test_workshop_empty_period(seeded: SeedStore) -> None:
    workshop_empty_result = workshop_flow_report(seeded, "2026-06")
    orders = section(workshop_empty_result, "orders")
    assert orders["orders"] == 0
    assert orders["done_bp"] is None
    assert orders["overdue_open_codes"] == []
    parts = section(workshop_empty_result, "parts")
    assert parts["issues"] == 0
    assert parts["net_units"] == 0
    inspections = section(workshop_empty_result, "inspections_loans")
    assert inspections["inspections"] == 0
    assert inspections["loans"] == 0
    cycle = section(workshop_empty_result, "cycle")
    assert cycle["units_per_done_order_x100"] is None


def test_safety_empty_period(seeded: SeedStore) -> None:
    safety_empty_result = safety_flow_report(seeded, "2026-06")
    actions = section(safety_empty_result, "actions")
    assert actions["actions"] == 0
    assert actions["completed_bp"] is None
    assert actions["overdue_open_codes"] == []
    hygiene = section(safety_empty_result, "hygiene")
    assert hygiene["swabs"] == 0
    assert hygiene["pass_bp"] is None
    assert hygiene["station_cover_bp"] is None
    recalls = section(safety_empty_result, "recalls_checks")
    assert recalls["recalls"] == 0
    assert recalls["trace_bp"] is None
    assert recalls["checks_done_bp"] is None
