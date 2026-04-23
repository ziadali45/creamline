"""Safety flow: exact action, hygiene, recall, and check figures."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore, section
from test_safety import seed_haccp, seed_swab
from test_safety_actions import seed_action, seed_pest

from creamline.domain_safety_flow import safety_flow_report


def _safety_scenario(seeded: SeedStore) -> None:
    seed_action(
        seeded,
        "ca-1",
        owner=ADMIN,
        opened_on="2026-06-02",
        due_on="2026-06-09",
    )
    seed_action(
        seeded,
        "ca-2",
        owner=ADMIN,
        severity="major",
        opened_on="2026-06-20",
        due_on="2026-06-25",
    )
    seed_swab(seeded, "swab-1", swabbed_on="2026-06-10", rlu=42, passed=1)
    seed_swab(
        seeded,
        "swab-2",
        swabbed_on="2026-06-11",
        rlu=900,
        passed=0,
        corrective_action="re-cleaned and re-swabbed",
    )
    seed_pest(seeded, "pest-1", visited_on="2026-06-05", next_due_on="2026-07-05")
    seed_haccp(seeded, "past-temp-1", due_on="2026-06-01")


def test_safety_flow_figures(seeded: SeedStore) -> None:
    _safety_scenario(seeded)
    safety_result = safety_flow_report(seeded, "2026-06")
    actions = section(safety_result, "actions")
    assert actions["actions"] == 2
    assert actions["overdue_open_codes"] == ["ca-1", "ca-2"]
    hygiene = section(safety_result, "hygiene")
    assert hygiene["swabs"] == 2
    assert hygiene["failed"] == 1
    assert hygiene["pass_bp"] == 5000
    assert hygiene["station_cover_bp"] == 9000
    assert hygiene["findings"] == 2
    recalls = section(safety_result, "recalls_checks")
    assert recalls["checks"] == 1
    assert recalls["checks_done_bp"] == 0
    gaps = section(safety_result, "gaps")
    assert gaps["action_verified_on"] is None


def test_safety_flow_cli(cli_admin: Cli) -> None:
    safety = cli_admin.group("safety")
    report = safety.json("safety-flow", "2026-06")
    assert report["actions"]["actions"] == 0
    assert report["hygiene"]["swabs"] == 0
