"""Safety area: lab limits, HACCP completion/recurrence, recall, trace."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import MAKER, QA, Cli, make, move
from test_packaging import seed_lot

from creamline.domain_safety import safety_summary, trace_scope
from creamline.errors import ConflictError, ValidationError
from creamline.store import Store


def test_lab_pass_flag_must_match_limit(seeded: Store) -> None:
    make(
        seeded,
        "lab_sample",
        "sample-1",
        source_type="lot",
        source_code="lot-1",
        sampled_on="2026-09-06",
        sampler=QA,
    )
    with pytest.raises(ValidationError) as caught:
        make(
            seeded,
            "lab_result",
            "res-1",
            sample="sample-1",
            analyte="listeria",
            result_value=10,
            limit_value=0,
            unit="cfu/g",
            passed=1,
        )
    assert caught.value.code == "lab_pass_mismatch"
    make(
        seeded,
        "lab_result",
        "res-1",
        sample="sample-1",
        analyte="listeria",
        result_value=10,
        limit_value=0,
        unit="cfu/g",
        passed=0,
    )
    make(
        seeded,
        "lab_result",
        "res-2",
        sample="sample-1",
        analyte="ecoli",
        result_value=5,
        limit_value=100,
        unit="cfu/g",
        passed=1,
    )
    summary = safety_summary(seeded, date(2026, 9, 7))
    failures = summary["lab_failures"]
    assert isinstance(failures, list) and len(failures) == 1
    assert failures[0]["analyte"] == "listeria"


def test_haccp_completion_and_recurrence(seeded: Store) -> None:
    make(
        seeded,
        "haccp_check",
        "past-temp-1",
        checkpoint="past-temp",
        area="pasteurisation",
        due_on="2026-09-01",
        interval_days=1,
    )
    with pytest.raises(ConflictError) as caught:
        move(seeded, "haccp_check", "past-temp-1", "done")
    assert caught.value.code == "haccp_result_required"
    seeded.update("haccp_check", "past-temp-1", {"result": "fail"}, MAKER)
    with pytest.raises(ConflictError) as caught:
        move(seeded, "haccp_check", "past-temp-1", "done")
    assert caught.value.code == "corrective_action_required"
    seeded.update(
        "haccp_check", "past-temp-1", {"corrective_action": "diverted and re-pasteurised"}, MAKER
    )
    move(seeded, "haccp_check", "past-temp-1", "done")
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
        make(
            seeded,
            "trace_link",
            code,
            from_type=from_type,
            from_code=from_code,
            to_type=to_type,
            to_code=to_code,
            relation=relation,
            linked_on="2026-09-06",
        )
    with pytest.raises(ConflictError) as caught:
        make(
            seeded,
            "trace_link",
            "link-dupe",
            from_type="supplier",
            from_code="hill-farm",
            to_type="milk_intake",
            to_code="load-001",
            relation="supplied_into",
            linked_on="2026-09-07",
        )
    assert caught.value.code == "trace_link_duplicate"
    with pytest.raises(ValidationError):
        make(
            seeded,
            "trace_link",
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
    make(
        seeded,
        "recall_case",
        "recall-1",
        lot="lot-1",
        opened_on="2026-09-08",
        reason="listeria result over limit",
        severity="high",
    )
    assert seeded.get("finished_lot", "lot-1")["status"] == "recalled"
    assert move(seeded, "recall_case", "recall-1", "contained")["status"] == "contained"


def test_safety_cli(cli_admin: Cli) -> None:
    cli_admin.ok(
        "safety",
        "haccp-check",
        "add",
        "--code",
        "chk-1",
        "--checkpoint",
        "cold-store-temp",
        "--area",
        "cold_store",
        "--due-on",
        "2026-09-01",
        actor=QA,
    )
    overdue = cli_admin.ok(
        "safety", "overdue-checks", "--on", "2026-09-10", json_output=True
    ).json()
    assert overdue["count"] == 1
    scope = cli_admin.ok("safety", "recall-scope", "lot-unknown", json_output=True).json()
    assert scope["reached_count"] == 0
    failures = cli_admin.ok("safety", "lab-failures", json_output=True).json()
    assert failures["count"] == 0
    summary = cli_admin.ok("safety", "summary", json_output=True).json()
    assert summary["trace_links"] == 0
