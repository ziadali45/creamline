"""Flow cycle sections: headline movement across each register."""

from __future__ import annotations

from conftest import SeedStore, section
from test_commercial_flow import _commercial_scenario
from test_operations_flow import _operations_scenario
from test_recovery_flow import _recovery_scenario
from test_retail_flow import _retail_scenario
from test_safety_flow import _safety_scenario
from test_visitor_flow import _visitor_scenario
from test_workshop_flow import _workshop_scenario

from creamline.domain_commercial_flow import commercial_flow_report
from creamline.domain_operations_flow import operations_flow_report
from creamline.domain_recovery_flow import recovery_flow_report
from creamline.domain_retail_flow import retail_flow_report
from creamline.domain_safety_flow import safety_flow_report
from creamline.domain_visitor_flow import visitor_flow_report
from creamline.domain_workshop_flow import workshop_flow_report


def test_commercial_cycle_section(seeded: SeedStore) -> None:
    _commercial_scenario(seeded)
    commercial_cycle_result = commercial_flow_report(seeded, "2026-06")
    cycle = section(commercial_cycle_result, "cycle")
    assert cycle == {
        "quoted_value_cents": 63_000,
        "accepted_value_cents": 45_000,
        "prices_effective": 1,
        "discounts_starting": 1,
    }


def test_recovery_cycle_section(seeded: SeedStore) -> None:
    _recovery_scenario(seeded)
    recovery_cycle_result = recovery_flow_report(seeded, "2026-06")
    cycle = section(recovery_cycle_result, "cycle")
    assert cycle["issued_cents"] == 19_500
    assert cycle["paid_in_period_cents"] == 11_500
    assert cycle["outstanding_on_issued_cents"] == 8_000
    assert cycle["notices_sent"] == 2


def test_retail_cycle_section(seeded: SeedStore) -> None:
    _retail_scenario(seeded)
    retail_cycle_result = retail_flow_report(seeded, "2026-06")
    cycle = section(retail_cycle_result, "cycle")
    assert cycle["spend_cents"] == 17_050
    assert cycle["points_earned"] == 170
    assert cycle["cards_sold"] == 2
    assert cycle["redeemed_cents"] == 1_850


def test_visitor_cycle_section(seeded: SeedStore) -> None:
    _visitor_scenario(seeded)
    visitor_cycle_result = visitor_flow_report(seeded, "2026-06")
    cycle = section(visitor_cycle_result, "cycle")
    assert cycle["visitors"] == 15
    assert cycle["tour_revenue_cents"] == 9_000
    assert cycle["event_fee_cents"] == 60_000


def test_workshop_cycle_section(seeded: SeedStore) -> None:
    _workshop_scenario(seeded)
    workshop_cycle_result = workshop_flow_report(seeded, "2026-06")
    cycle = section(workshop_cycle_result, "cycle")
    assert cycle["orders_opened"] == 2
    assert cycle["orders_done"] == 1
    assert cycle["issued_units"] == 4
    assert cycle["received_units"] == 6
    assert cycle["units_per_done_order_x100"] == 400


def test_safety_cycle_section(seeded: SeedStore) -> None:
    _safety_scenario(seeded)
    safety_cycle_result = safety_flow_report(seeded, "2026-06")
    cycle = section(safety_cycle_result, "cycle")
    assert cycle == {
        "actions_opened": 2,
        "actions_completed": 0,
        "swabs_failed": 1,
        "pest_findings": 2,
    }


def test_operations_cycle_section(seeded: SeedStore) -> None:
    _operations_scenario(seeded)
    operations_cycle_result = operations_flow_report(seeded, "2026-06")
    cycle = section(operations_cycle_result, "cycle")
    assert cycle == {
        "tasks_due": 2,
        "tasks_done": 1,
        "downtime_events": 1,
        "production_lost_ml": 250_000,
    }
