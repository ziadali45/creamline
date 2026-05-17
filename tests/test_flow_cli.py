"""Flow commands: period rows state empty sections exactly."""

from __future__ import annotations

from conftest import Cli


def test_commercial_flow_command(cli_admin: Cli) -> None:
    commercial = cli_admin.group("commercial")
    commercial_cli_result = commercial.json("commercial-flow", "2026-06")
    assert commercial_cli_result["period"] == "2026-06"
    assert commercial_cli_result["quotations"]["quotations"] == 0
    assert commercial_cli_result["quotations"]["value_cents"] == 0
    assert commercial_cli_result["prices_discounts"]["prices"] == 0
    assert commercial_cli_result["prices_discounts"]["discounts"] == 0
    assert commercial_cli_result["terms_targets"]["terms"] == 0
    assert commercial_cli_result["terms_targets"]["targets"] == 0
    assert commercial_cli_result["cycle"]["quoted_value_cents"] == 0
    assert commercial_cli_result["previous"]["period"] == "2026-05"
    assert commercial_cli_result["gaps"]["quotation_decided_on"] is None


def test_recovery_flow_command(cli_admin: Cli) -> None:
    finance = cli_admin.group("finance")
    recovery_cli_result = finance.json("recovery-flow", "2026-06")
    assert recovery_cli_result["period"] == "2026-06"
    assert recovery_cli_result["invoices"]["invoices"] == 0
    assert recovery_cli_result["invoices"]["amount_cents"] == 0
    assert recovery_cli_result["payments"]["payments"] == 0
    assert recovery_cli_result["dunning"]["notices"] == 0
    assert recovery_cli_result["promises"]["promises"] == 0
    assert recovery_cli_result["plans"]["plans"] == 0
    assert recovery_cli_result["cohort"]["open_invoices"] == 0
    assert recovery_cli_result["previous"]["period"] == "2026-05"
    assert recovery_cli_result["gaps"]["promise_decided_on"] is None


def test_retail_flow_command(cli_admin: Cli) -> None:
    retail = cli_admin.group("retail")
    retail_cli_result = retail.json("retail-flow", "2026-06")
    assert retail_cli_result["period"] == "2026-06"
    assert retail_cli_result["loyalty"]["members_joined"] == 0
    assert retail_cli_result["loyalty"]["points_earned"] == 0
    assert retail_cli_result["gift_cards"]["cards_sold"] == 0
    assert retail_cli_result["gift_cards"]["redeemed_cents"] == 0
    assert retail_cli_result["promotions"]["promotions"] == 0
    assert retail_cli_result["tills_wastage"]["tills"] == 0
    assert retail_cli_result["cycle"]["spend_cents"] == 0
    assert retail_cli_result["previous"]["period"] == "2026-05"
    assert retail_cli_result["gaps"]["basket_units"] is None


def test_visitor_flow_command(cli_admin: Cli) -> None:
    visitors = cli_admin.group("visitors")
    visitor_cli_result = visitors.json("visitor-flow", "2026-06")
    assert visitor_cli_result["period"] == "2026-06"
    assert visitor_cli_result["tours"]["bookings"] == 0
    assert visitor_cli_result["tours"]["party_size"] == 0
    assert visitor_cli_result["tastings_passes"]["sessions"] == 0
    assert visitor_cli_result["tastings_passes"]["passes_sold"] == 0
    assert visitor_cli_result["events_feedback"]["events"] == 0
    assert visitor_cli_result["events_feedback"]["feedback"] == 0
    assert visitor_cli_result["cycle"]["visitors"] == 0
    assert visitor_cli_result["previous"]["period"] == "2026-05"
    assert visitor_cli_result["gaps"]["booking_lead_days"] is None


def test_workshop_flow_command(cli_admin: Cli) -> None:
    workshop = cli_admin.group("workshop")
    workshop_cli_result = workshop.json("workshop-flow", "2026-06")
    assert workshop_cli_result["period"] == "2026-06"
    assert workshop_cli_result["orders"]["orders"] == 0
    assert workshop_cli_result["orders"]["done"] == 0
    assert workshop_cli_result["parts"]["issues"] == 0
    assert workshop_cli_result["parts"]["issued_units"] == 0
    assert workshop_cli_result["inspections_loans"]["inspections"] == 0
    assert workshop_cli_result["inspections_loans"]["loans"] == 0
    assert workshop_cli_result["cycle"]["orders_opened"] == 0
    assert workshop_cli_result["previous"]["period"] == "2026-05"
    assert workshop_cli_result["gaps"]["labour_minutes"] is None


def test_safety_flow_command(cli_admin: Cli) -> None:
    safety = cli_admin.group("safety")
    safety_cli_result = safety.json("safety-flow", "2026-06")
    assert safety_cli_result["period"] == "2026-06"
    assert safety_cli_result["actions"]["actions"] == 0
    assert safety_cli_result["actions"]["completed"] == 0
    assert safety_cli_result["hygiene"]["swabs"] == 0
    assert safety_cli_result["hygiene"]["failed"] == 0
    assert safety_cli_result["recalls_checks"]["recalls"] == 0
    assert safety_cli_result["recalls_checks"]["checks"] == 0
    assert safety_cli_result["cycle"]["actions_opened"] == 0
    assert safety_cli_result["previous"]["period"] == "2026-05"
    assert safety_cli_result["gaps"]["action_verified_on"] is None


def test_operations_flow_command(cli_admin: Cli) -> None:
    operations = cli_admin.group("operations")
    operations_cli_result = operations.json("operations-flow", "2026-06")
    assert operations_cli_result["period"] == "2026-06"
    assert operations_cli_result["maintenance"]["tasks"] == 0
    assert operations_cli_result["maintenance"]["done"] == 0
    assert operations_cli_result["downtime"]["downtime"] == 0
    assert operations_cli_result["downtime"]["production_lost_ml"] == 0
    assert operations_cli_result["cip_boiler"]["cycles"] == 0
    assert operations_cli_result["cip_boiler"]["alarms"] == 0
    assert operations_cli_result["cycle"]["tasks_due"] == 0
    assert operations_cli_result["previous"]["period"] == "2026-05"
    assert operations_cli_result["gaps"]["open_downtime_minutes"] is None
