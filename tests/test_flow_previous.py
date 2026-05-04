"""Flow previous periods: June cohorts state as July previous."""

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


def test_commercial_previous_period(seeded: SeedStore) -> None:
    _commercial_scenario(seeded)
    commercial_previous_result = commercial_flow_report(seeded, "2026-07")
    previous = section(commercial_previous_result, "previous")
    assert previous["period"] == "2026-06"
    assert previous["quotations"] == 2
    assert previous["prices_effective"] == 1
    assert previous["quotations_delta"] == -2
    quotations = section(commercial_previous_result, "quotations")
    assert quotations["quotations"] == 0


def test_recovery_previous_period(seeded: SeedStore) -> None:
    _recovery_scenario(seeded)
    recovery_previous_result = recovery_flow_report(seeded, "2026-07")
    previous = section(recovery_previous_result, "previous")
    assert previous["period"] == "2026-06"
    assert previous["invoices_issued"] == 3
    assert previous["issued_cents"] == 19_500
    assert previous["payments"] == 3
    assert previous["paid_cents"] == 11_500
    assert previous["notices_sent"] == 2
    assert previous["issued_delta_cents"] == -19_500
    assert previous["paid_delta_cents"] == -11_500


def test_retail_previous_period(seeded: SeedStore) -> None:
    _retail_scenario(seeded)
    retail_previous_result = retail_flow_report(seeded, "2026-07")
    previous = section(retail_previous_result, "previous")
    assert previous["period"] == "2026-06"
    assert previous["members_joined"] == 2
    assert previous["points_earned"] == 170
    assert previous["spend_cents"] == 17_050
    assert previous["cards_sold"] == 2
    assert previous["spend_delta_cents"] == -17_050
    assert previous["joined_delta"] == -2


def test_visitor_previous_period(seeded: SeedStore) -> None:
    _visitor_scenario(seeded)
    visitor_previous_result = visitor_flow_report(seeded, "2026-07")
    previous = section(visitor_previous_result, "previous")
    assert previous["period"] == "2026-06"
    assert previous["tour_bookings"] == 2
    assert previous["party_size"] == 10
    assert previous["feedback"] == 2
    assert previous["party_delta"] == -10


def test_workshop_previous_period(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    workshop_previous_result = workshop_flow_report(seeded, "2026-07")
    previous = section(workshop_previous_result, "previous")
    assert previous["period"] == "2026-06"
    assert previous["orders_opened"] == 2
    assert previous["part_issues"] == 1
    assert previous["issued_units"] == 4
    assert previous["opened_delta"] == -2


def test_safety_previous_period(seeded: SeedStore) -> None:
    _safety_scenario(seeded)
    safety_previous_result = safety_flow_report(seeded, "2026-07")
    previous = section(safety_previous_result, "previous")
    assert previous["period"] == "2026-06"
    assert previous["actions_opened"] == 2
    assert previous["swabs"] == 2
    assert previous["swabs_failed"] == 1
    assert previous["opened_delta"] == -2
