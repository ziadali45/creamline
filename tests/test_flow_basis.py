"""Flow basis and gaps: derivations and undeterminable figures."""

from __future__ import annotations

from conftest import SeedStore, section

from creamline.domain_commercial_flow import commercial_flow_report
from creamline.domain_recovery_flow import recovery_flow_report
from creamline.domain_retail_flow import retail_flow_report
from creamline.domain_safety_flow import safety_flow_report
from creamline.domain_visitor_flow import visitor_flow_report
from creamline.domain_workshop_flow import workshop_flow_report


def test_commercial_basis_and_gaps(seeded: SeedStore) -> None:
    commercial_basis_result = commercial_flow_report(seeded, "2026-06")
    assert commercial_basis_result["period"] == "2026-06"
    basis = section(commercial_basis_result, "basis")
    assert set(basis) == {
        "quotations",
        "prices_discounts",
        "terms_targets",
        "previous",
        "gaps",
    }
    assert "quoted in the period" in str(basis["quotations"])
    assert "prices effective" in str(basis["prices_discounts"])
    gaps = section(commercial_basis_result, "gaps")
    assert gaps == {
        "quotation_decided_on": None,
        "discount_redemption_cents": None,
        "price_change_approved_on": None,
    }


def test_recovery_basis_and_gaps(seeded: SeedStore) -> None:
    recovery_basis_result = recovery_flow_report(seeded, "2026-06")
    assert recovery_basis_result["period"] == "2026-06"
    basis = section(recovery_basis_result, "basis")
    assert "issued in the period" in str(basis["invoices"])
    assert "recorded payments" in str(basis["payments"])
    assert "notices sent" in str(basis["dunning"])
    gaps = section(recovery_basis_result, "gaps")
    assert gaps == {
        "promise_decided_on": None,
        "hold_released_on": None,
        "write_off_recovered_cents": None,
        "payment_allocation_reference": None,
    }


def test_retail_basis_and_gaps(seeded: SeedStore) -> None:
    retail_basis_result = retail_flow_report(seeded, "2026-06")
    assert retail_basis_result["period"] == "2026-06"
    basis = section(retail_basis_result, "basis")
    assert "members joined" in str(basis["loyalty"])
    assert "cards sold" in str(basis["gift_cards"])
    assert "till variance" in str(basis["tills_wastage"])
    gaps = section(retail_basis_result, "gaps")
    assert gaps == {
        "promotion_sales_share_bp": None,
        "basket_units": None,
        "gift_card_purchaser_member": None,
    }


def test_visitor_basis_and_gaps(seeded: SeedStore) -> None:
    visitor_basis_result = visitor_flow_report(seeded, "2026-06")
    assert visitor_basis_result["period"] == "2026-06"
    basis = section(visitor_basis_result, "basis")
    assert "bookings and assignments" in str(basis["tours"])
    assert "sessions and pass visits" in str(basis["tastings_passes"])
    assert "events and feedback" in str(basis["events_feedback"])
    gaps = section(visitor_basis_result, "gaps")
    assert gaps == {
        "tour_to_return_conversion_bp": None,
        "booking_lead_days": None,
        "feedback_booking_code": None,
    }


def test_workshop_basis_and_gaps(seeded: SeedStore) -> None:
    workshop_basis_result = workshop_flow_report(seeded, "2026-06")
    assert workshop_basis_result["period"] == "2026-06"
    basis = section(workshop_basis_result, "basis")
    assert "opened in the period" in str(basis["orders"])
    assert "issues and receipts" in str(basis["parts"])
    assert "inspected and loaned" in str(basis["inspections_loans"])
    gaps = section(workshop_basis_result, "gaps")
    assert gaps == {
        "labour_minutes": None,
        "work_order_downtime_minutes": None,
        "part_issue_returned_on": None,
    }


def test_safety_basis_and_gaps(seeded: SeedStore) -> None:
    safety_basis_result = safety_flow_report(seeded, "2026-06")
    assert safety_basis_result["period"] == "2026-06"
    basis = section(safety_basis_result, "basis")
    assert "opened in the period" in str(basis["actions"])
    assert "swabbed, cleaned, and visited" in str(basis["hygiene"])
    assert "recalls opened" in str(basis["recalls_checks"])
    gaps = section(safety_basis_result, "gaps")
    assert gaps == {
        "action_verified_on": None,
        "swab_reswab_link": None,
        "recall_closed_on": None,
    }
