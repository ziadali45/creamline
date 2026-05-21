"""Flow periods: year boundary previous period derivation."""

from __future__ import annotations

from conftest import SeedStore, section

from creamline.domain_commercial_flow import commercial_flow_report
from creamline.domain_operations_flow import operations_flow_report
from creamline.domain_recovery_flow import recovery_flow_report
from creamline.domain_retail_flow import retail_flow_report
from creamline.domain_safety_flow import safety_flow_report
from creamline.domain_visitor_flow import visitor_flow_report
from creamline.domain_workshop_flow import workshop_flow_report


def test_flow_previous_year_boundary(seeded: SeedStore) -> None:
    commercial_january_result = commercial_flow_report(seeded, "2027-01")
    assert section(commercial_january_result, "previous")["period"] == "2026-12"
    recovery_january_result = recovery_flow_report(seeded, "2027-01")
    assert section(recovery_january_result, "previous")["period"] == "2026-12"
    retail_january_result = retail_flow_report(seeded, "2027-01")
    assert section(retail_january_result, "previous")["period"] == "2026-12"
    visitor_january_result = visitor_flow_report(seeded, "2027-01")
    assert section(visitor_january_result, "previous")["period"] == "2026-12"
    workshop_january_result = workshop_flow_report(seeded, "2027-01")
    assert section(workshop_january_result, "previous")["period"] == "2026-12"
    safety_january_result = safety_flow_report(seeded, "2027-01")
    assert section(safety_january_result, "previous")["period"] == "2026-12"
    operations_january_result = operations_flow_report(seeded, "2027-01")
    assert section(operations_january_result, "previous")["period"] == "2026-12"
