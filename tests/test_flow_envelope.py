"""Flow envelopes: period, basis, sections, and gaps keys."""

from __future__ import annotations

from conftest import SeedStore

from creamline.domain_commercial_flow import commercial_flow_report
from creamline.domain_operations_flow import operations_flow_report
from creamline.domain_recovery_flow import recovery_flow_report
from creamline.domain_retail_flow import retail_flow_report
from creamline.domain_safety_flow import safety_flow_report
from creamline.domain_visitor_flow import visitor_flow_report
from creamline.domain_workshop_flow import workshop_flow_report


def test_commercial_envelope_keys(seeded: SeedStore) -> None:
    commercial_envelope_result = commercial_flow_report(seeded, "2026-06")
    assert set(commercial_envelope_result) == {
        "period",
        "basis",
        "quotations",
        "prices_discounts",
        "terms_targets",
        "cycle",
        "previous",
        "gaps",
    }


def test_recovery_envelope_keys(seeded: SeedStore) -> None:
    recovery_envelope_result = recovery_flow_report(seeded, "2026-06")
    assert set(recovery_envelope_result) == {
        "period",
        "basis",
        "invoices",
        "payments",
        "dunning",
        "promises",
        "plans",
        "holds_writeoffs",
        "cohort",
        "cycle",
        "previous",
        "gaps",
    }


def test_retail_envelope_keys(seeded: SeedStore) -> None:
    retail_envelope_result = retail_flow_report(seeded, "2026-06")
    assert set(retail_envelope_result) == {
        "period",
        "basis",
        "loyalty",
        "gift_cards",
        "promotions",
        "tills_wastage",
        "cycle",
        "previous",
        "gaps",
    }


def test_visitor_envelope_keys(seeded: SeedStore) -> None:
    visitor_envelope_result = visitor_flow_report(seeded, "2026-06")
    assert set(visitor_envelope_result) == {
        "period",
        "basis",
        "tours",
        "tastings_passes",
        "events_feedback",
        "cycle",
        "previous",
        "gaps",
    }


def test_workshop_envelope_keys(seeded: SeedStore) -> None:
    workshop_envelope_result = workshop_flow_report(seeded, "2026-06")
    assert set(workshop_envelope_result) == {
        "period",
        "basis",
        "orders",
        "parts",
        "inspections_loans",
        "cycle",
        "previous",
        "gaps",
    }


def test_safety_envelope_keys(seeded: SeedStore) -> None:
    safety_envelope_result = safety_flow_report(seeded, "2026-06")
    assert set(safety_envelope_result) == {
        "period",
        "basis",
        "actions",
        "hygiene",
        "recalls_checks",
        "cycle",
        "previous",
        "gaps",
    }


def test_operations_envelope_keys(seeded: SeedStore) -> None:
    operations_envelope_result = operations_flow_report(seeded, "2026-06")
    assert set(operations_envelope_result) == {
        "period",
        "basis",
        "maintenance",
        "downtime",
        "cip_boiler",
        "cycle",
        "previous",
        "gaps",
    }
