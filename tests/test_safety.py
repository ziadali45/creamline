"""Safety area: lab limits, HACCP completion/recurrence, recall, trace."""

from __future__ import annotations

from datetime import date

from conftest import MAKER, QA, Cli, SeedStore, refuses, seeder
from test_packaging import seed_lot

from creamline.domain_safety import safety_summary, trace_scope
from creamline.store import Store

seed_result = seeder(
    "lab_result",
    {
        "sample": "sample-1",
        "analyte": "listeria",
        "result_value": 10,
        "limit_value": 0,
        "unit": "cfu/g",
        "passed": 0,
    },
)


seed_link = seeder(
    "trace_link",
    {
        "from_type": "supplier",
        "from_code": "hill-farm",
        "to_type": "milk_intake",
        "to_code": "load-001",
        "relation": "supplied_into",
        "linked_on": "2026-09-06",
    },
)


def test_lab_pass_flag_must_match_limit(seeded: Store) -> None:
    seeded.make(
        "lab_sample",
        "sample-1",
        source_type="lot",
        source_code="lot-1",
        sampled_on="2026-09-06",
        sampler=QA,
    )
    with refuses("lab_pass_mismatch"):
        seed_result(seeded, "res-1", passed=1)
    seed_result(seeded, "res-1")
    seed_result(seeded, "res-2", analyte="ecoli", result_value=5, limit_value=100, passed=1)
    summary = safety_summary(seeded, date(2026, 9, 7))
    failures = summary["lab_failures"]
    assert isinstance(failures, list) and len(failures) == 1
    assert failures[0]["analyte"] == "listeria"


def test_haccp_completion_and_recurrence(seeded: Store) -> None:
    seeded.make(
        "haccp_check",
        "past-temp-1",
        checkpoint="past-temp",
        area="pasteurisation",
        due_on="2026-09-01",
        interval_days=1,
    )
    with refuses("haccp_result_required"):
        seeded.move("haccp_check", "past-temp-1", "done")
    seeded.update("haccp_check", "past-temp-1", {"result": "fail"}, MAKER)
    with refuses("corrective_action_required"):
        seeded.move("haccp_check", "past-temp-1", "done")
    seeded.update(
        "haccp_check", "past-temp-1", {"corrective_action": "diverted and re-pasteurised"}, MAKER
    )
    seeded.move("haccp_check", "past-temp-1", "done")
    done = seeded.get("haccp_check", "past-temp-1")
    assert done["checked_on"] == date.today().isoformat()
    pending = seeded.all_records("haccp_check", filters={"status": "pending"})
    assert [(row["code"], row["due_on"]) for row in pending] == [("past-temp-2", "2026-09-02")]
    summary = safety_summary(seeded, date(2026, 9, 10))
    overdue = summary["haccp_overdue"]
    assert isinstance(overdue, list) and overdue[0]["code"] == "past-temp-2"


def test_recall_moves_lot_and_trace_scope_walks(seeded: Store) -> None:
    seed_lot(seeded)
    links = [
        ("link-1", "supplier", "hill-farm", "milk_intake", "load-001", "supplied_into"),
        ("link-2", "milk_intake", "load-001", "silo", "silo-1", "stored_in"),
        ("link-3", "silo", "silo-1", "vat_batch", "batch-1", "made_into"),
        ("link-4", "cheese_wheel", "wheel-1", "finished_lot", "lot-1", "packed_from"),
        ("link-5", "vat_batch", "batch-1", "cheese_wheel", "wheel-1", "made_into"),
        ("link-6", "finished_lot", "lot-1", "customer", "deli", "shipped_to"),
    ]
    for code, from_type, from_code, to_type, to_code, relation in links:
        seed_link(
            seeded,
            code,
            from_type=from_type,
            from_code=from_code,
            to_type=to_type,
            to_code=to_code,
            relation=relation,
        )
    with refuses("trace_link_duplicate"):
        seed_link(seeded, "link-dupe", linked_on="2026-09-07")
    with refuses():
        seed_link(
            seeded,
            "link-self",
            from_type="silo",
            from_code="silo-1",
            to_type="silo",
            to_code="silo-1",
            relation="stored_in",
            linked_on="2026-09-07",
        )
    scope = trace_scope(seeded, "lot-1")
    reached = {row["code"] for row in scope["reached"]}  # type: ignore[union-attr]
    assert reached == {"hill-farm", "load-001", "silo-1", "batch-1", "wheel-1", "deli"}
    seeded.make(
        "recall_case",
        "recall-1",
        lot="lot-1",
        opened_on="2026-09-08",
        reason="listeria result over limit",
        severity="high",
    )
    assert seeded.get("finished_lot", "lot-1")["status"] == "recalled"
    assert seeded.move("recall_case", "recall-1", "contained")["status"] == "contained"


def test_safety_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "safety",
        "haccp-check",
        "chk-1",
        checkpoint="cold-store-temp",
        area="cold_store",
        due_on="2026-09-01",
        actor=QA,
    )
    overdue = cli_admin.json("safety", "overdue-checks", "--on", "2026-09-10")
    assert overdue["count"] == 1
    scope = cli_admin.json("safety", "recall-scope", "lot-unknown")
    assert scope["reached_count"] == 0
    failures = cli_admin.json("safety", "lab-failures")
    assert failures["count"] == 0
    summary = cli_admin.json("safety", "summary")
    assert summary["trace_links"] == 0


seed_swab = seeder(
    "atp_swab",
    {
        "equipment": "past-1",
        "swabbed_on": "2026-06-10",
        "surface": "filler head",
        "rlu": 42,
        "passed": 1,
    },
)


def test_atp_swab_pass_flag_must_match_reading(seeded: SeedStore) -> None:
    from test_operations import seed_equipment

    seed_equipment(seeded)
    seed_swab(seeded, "swab-1")
    with refuses("swab_pass_mismatch"):
        seed_swab(seeded, "swab-2", rlu=900, passed=1)
    with refuses("swab_corrective_action_required"):
        seed_swab(seeded, "swab-2", rlu=900, passed=0)
    seed_swab(
        seeded,
        "swab-2",
        rlu=900,
        passed=0,
        corrective_action="re-cleaned and re-swabbed",
    )
    from datetime import date

    from creamline.domain_safety import swab_report

    failures = swab_report(seeded, date(2026, 6, 12), 7)
    assert [row["code"] for row in failures] == ["swab-2"]
    assert swab_report(seeded, date(2026, 7, 1), 7) == []


def test_swab_failures_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "operations",
        "equipment",
        "past-1",
        name="Pasteuriser 1",
        kind="pasteuriser",
    )
    from datetime import date

    cli_admin.add(
        "safety",
        "atp-swab",
        "swab-1",
        equipment="past-1",
        swabbed_on=date.today().isoformat(),
        surface="filler head",
        rlu=900,
        passed=0,
        corrective_action="re-cleaned",
    )
    report = cli_admin.json("safety", "swab-failures", "--within-days", "7")
    assert report["count"] == 1
    assert report["swabs"][0]["rlu"] == 900
