"""Roster flow through the workforce CLI command."""

from __future__ import annotations

from conftest import ADMIN, Cli


def test_roster_flow_command(cli_admin: Cli) -> None:
    workforce = cli_admin.group("workforce")
    operations = cli_admin.group("operations")
    workforce.add(
        "staff-member",
        "mia-flow",
        name="Mia Flow",
        role="maker",
        started_on="2025-03-01",
        hourly_rate_cents=1850,
    )
    workforce.add(
        "staff-member",
        "tom-flow",
        name="Tom Flow",
        role="packer",
        started_on="2025-04-01",
        hourly_rate_cents=1600,
    )
    workforce.add(
        "absence",
        "abs-flow",
        staff="mia-flow",
        kind="holiday",
        starts_on="2026-06-02",
        ends_on="2026-06-04",
    )
    workforce.run("absence", "transition", "abs-flow", "approved", actor=ADMIN)
    operations.add(
        "shift",
        "shift-flow",
        staff_name="Mia Flow",
        role="maker",
        shift_on="2026-06-03",
        starts_at="06:00",
        ends_at="14:00",
    )
    operations.run("shift", "transition", "shift-flow", "worked")
    operations.add(
        "shift",
        "shift-flow-2",
        staff_name="Tom Flow",
        role="packer",
        shift_on="2026-06-05",
        starts_at="14:00",
        ends_at="22:00",
    )
    operations.run("shift", "transition", "shift-flow-2", "worked")
    workforce.add(
        "shift-swap",
        "swap-flow",
        requester="mia-flow",
        counterpart="tom-flow",
        shift_on="2026-06-15",
        shift_label="early",
        reason="holiday",
    )
    workforce.run("shift-swap", "transition", "swap-flow", "accepted", actor=ADMIN)
    report = workforce.json("roster-flow", "2026-06")
    assert report["period"] == "2026-06"
    assert report["absences"]["absence_days"] == 3
    assert report["absences"]["by_kind"]["holiday"]["share_bp"] == 10000
    assert report["shifts"]["worked_minutes"] == 960
    assert report["shifts"]["by_label"] == {"early": 1, "late": 1}
    assert report["swaps"]["acceptance_bp"] == 10000
    assert report["conflicts"]["worked_while_absent"][0]["shift"] == "shift-flow"
    assert report["previous"]["period"] == "2026-05"
    assert report["gaps"]["swap_decided_on"] is None


def test_roster_flow_command_refuses_bad_period(cli_admin: Cli) -> None:
    result = cli_admin.run("workforce", "roster-flow", "2026-13", json_output=True)
    assert result.code != 0
    assert "invalid_period" in result.out + result.err
