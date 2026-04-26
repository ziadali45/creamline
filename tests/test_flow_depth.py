"""Flow depth: customer, product, and concentration cells."""

from __future__ import annotations

from conftest import SeedStore, section
from test_commercial_flow import _commercial_scenario
from test_recovery_flow import _recovery_scenario
from test_retail_flow import _retail_scenario
from test_safety_flow import _safety_scenario
from test_visitor_flow import _visitor_scenario
from test_workshop_flow import _workshop_scenario

from creamline.domain_commercial_flow import commercial_flow_report
from creamline.domain_recovery_flow import recovery_flow_report
from creamline.domain_retail_flow import retail_flow_report
from creamline.domain_safety_flow import safety_flow_report
from creamline.domain_visitor_flow import visitor_flow_report
from creamline.domain_workshop_flow import workshop_flow_report


def test_commercial_depth_cells(seeded: SeedStore) -> None:
    _commercial_scenario(seeded)
    commercial_depth_result = commercial_flow_report(seeded, "2026-06")
    quotations = section(commercial_depth_result, "quotations")
    assert quotations["by_customer"] == {"deli": {"quotations": 2, "value_cents": 63_000}}
    assert quotations["by_status"] == {"accepted": 1, "declined": 1}
    assert quotations["lines"] == 3
    assert quotations["lines_by_product"] == {
        "brie 200g": 1,
        "cheddar 250g": 2,
    }
    assert quotations["value_distribution_cents"] == {
        "count": 2,
        "total": 63_000,
        "mean": 31_500,
        "median": 31_500,
        "min": 18_000,
        "max": 45_000,
    }
    prices = section(commercial_depth_result, "prices_discounts")
    assert prices["products_priced"] == ["cheddar 250g"]
    assert prices["discount_bp"]["mean"] == 750
    assert prices["discount_window_days"]["total"] == 30
    terms = section(commercial_depth_result, "terms_targets")
    assert terms["targets_by_channel"] == {
        "wholesale": {
            "targets": 1,
            "target_cents": 50_000,
            "target_units": 600,
        }
    }
    cycle = section(commercial_depth_result, "cycle")
    assert cycle["quoted_value_cents"] == 63_000
    assert cycle["accepted_value_cents"] == 45_000
    previous = section(commercial_depth_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["quotations_delta"] == 2


def test_recovery_depth_cells(seeded: SeedStore) -> None:
    _recovery_scenario(seeded)
    recovery_depth_result = recovery_flow_report(seeded, "2026-06")
    invoices = section(recovery_depth_result, "invoices")
    assert invoices["issued_by_weekday"] == {"monday": 1, "wednesday": 2}
    payments = section(recovery_depth_result, "payments")
    assert payments["by_method"] == {
        "bank": {"payments": 3, "amount_cents": 11_500, "share_bp": 10_000}
    }
    dunning = section(recovery_depth_result, "dunning")
    assert dunning["by_channel"] == {"email": 1, "post": 1}
    assert dunning["by_level"] == {
        "1": {"notices": 1, "fees_cents": 0, "invoices": 1},
        "2": {"notices": 1, "fees_cents": 500, "invoices": 1},
    }
    promises = section(recovery_depth_result, "promises")
    assert promises["by_status"] == {"promised": 1}
    assert promises["overdue_live_codes"] == ["prom-c"]
    plans = section(recovery_depth_result, "plans")
    assert plans["plans"] == 0
    assert plans["mean_instalment_cents"] is None


def test_retail_depth_cells(seeded: SeedStore) -> None:
    _retail_scenario(seeded)
    retail_depth_result = retail_flow_report(seeded, "2026-06")
    loyalty = section(retail_depth_result, "loyalty")
    assert loyalty["by_kind"] == {"earn": 2, "redeem": 1}
    assert loyalty["by_member"]["ana"] == {
        "transactions": 2,
        "points": 80,
        "spend_cents": 12_050,
    }
    assert loyalty["by_member"]["ben"] == {
        "transactions": 1,
        "points": 50,
        "spend_cents": 5_000,
    }
    cards = section(retail_depth_result, "gift_cards")
    assert cards["cards_by_status"] == {"active": 2}
    assert cards["redeemed_share_bp"] == 2313
    promotions = section(retail_depth_result, "promotions")
    assert promotions["promotions"] == 1
    assert promotions["active_at_period_end_codes"] == []
    tills = section(retail_depth_result, "tills_wastage")
    assert tills["by_till"] == {
        "shop-1": {"days": 1, "expected_cents": 85_000, "variance_cents": -300}
    }
    assert tills["wastage_by_reason"] == {"expired": 1}
    previous = section(retail_depth_result, "previous")
    assert previous["joined_delta"] == 2


def test_visitor_depth_cells(seeded: SeedStore) -> None:
    _visitor_scenario(seeded)
    visitor_depth_result = visitor_flow_report(seeded, "2026-06")
    tours = section(visitor_depth_result, "tours")
    assert tours["by_status"] == {"completed": 1, "no_show": 1}
    assert tours["booked_revenue_cents"] == 13_800
    assert tours["by_guide"] == {"guide-mia": {"tours": 1, "party_size": 6}}
    assert tours["by_language"] == {"english": 1}
    tastings = section(visitor_depth_result, "tastings_passes")
    assert tastings["seats_offered"] == 10
    assert tastings["seats_booked"] == 7
    assert tastings["fill_bp"] == 7000
    assert tastings["held_revenue_cents"] == 17_500
    events = section(visitor_depth_result, "events_feedback")
    assert events["events_by_venue"] == {"tasting_room": 1}
    assert events["feedback_by_source"] == {"tasting": 1, "tour": 1}
    assert events["would_return_bp"] == 5000
    previous = section(visitor_depth_result, "previous")
    assert previous["party_delta"] == 10


def test_workshop_safety_depth_cells(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    workshop_depth_result = workshop_flow_report(seeded, "2026-06")
    orders = section(workshop_depth_result, "orders")
    assert orders["by_priority"] == {"high": 1, "low": 1}
    assert orders["by_equipment"] == {"past-1": 2}
    assert orders["lead_days"]["count"] == 1
    parts = section(workshop_depth_result, "parts")
    assert parts["by_part"] == {"gasket-1": {"issues": 1, "units": 4}}
    assert parts["received_value_cents"] == 7_800
    cycle = section(workshop_depth_result, "cycle")
    assert cycle["units_per_done_order_x100"] == 400
    _safety_scenario(seeded)
    safety_depth_result = safety_flow_report(seeded, "2026-06")
    actions = section(safety_depth_result, "actions")
    assert actions["by_severity"] == {"critical": 1, "major": 1}
    assert actions["by_source"] == {"haccp_check": 2}
    hygiene = section(safety_depth_result, "hygiene")
    assert hygiene["rlu"]["max"] == 900
    assert hygiene["failed_codes"] == ["swab-2"]
    recalls = section(safety_depth_result, "recalls_checks")
    assert recalls["checks_by_area"] == {"pasteurisation": 1}
