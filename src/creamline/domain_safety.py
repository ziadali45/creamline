"""Safety domain rules: lab limits, HACCP completion, recall, trace scope.

A lab result's passed flag must match result against its upper
limit. HACCP completion needs a result, a check date, and a
corrective action on failure; interval checks reschedule through
the shared scheduling mechanics. Opening a recall moves the lot to
recalled atomically. Trace links refuse self-edges and duplicates;
recall scope walks the link graph in both directions from a code.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.scheduling import schedule_next, stamp_completion
from creamline.summaries import merged_summary

if TYPE_CHECKING:
    from creamline.store import Store


def _result_validate(store: Store, values: Record, existing: Record | None) -> None:
    result = int(values.get("result_value") or 0)
    limit = int(values.get("limit_value") or 0)
    expected = 1 if result <= limit else 0
    if int(values.get("passed") or 0) != expected:
        raise ValidationError(
            "lab_pass_mismatch",
            f"result {result} against limit {limit} is "
            f"{'a pass' if expected else 'a failure'}, not passed={values.get('passed')}",
        )


def _check_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "done":
        return
    if record["result"] not in ("pass", "fail"):
        raise conflict(
            "haccp_result_required",
            f"check {record['code']!r} needs a pass/fail result before completion",
        )
    if record["result"] == "fail" and not str(record.get("corrective_action") or "").strip():
        raise conflict(
            "corrective_action_required",
            f"failed check {record['code']!r} needs a corrective action",
        )


def _check_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "done":
        return
    stamp_completion(store, "haccp_check", record, actor, field="checked_on")
    siblings = store.all_records("haccp_check", filters={"checkpoint": str(record["checkpoint"])})
    schedule_next(
        store,
        "haccp_check",
        record,
        actor,
        code=f"{record['checkpoint']}-{len(siblings) + 1}",
        values={"checkpoint": record["checkpoint"], "area": record["area"]},
    )


def _recall_after_create(store: Store, record: Record, actor: str) -> None:
    lot = store.get("finished_lot", str(record["lot"]))
    if lot["status"] != "recalled":
        store.transition("finished_lot", str(record["lot"]), "recalled", actor)


def _link_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    if (values.get("from_type"), values.get("from_code")) == (
        values.get("to_type"),
        values.get("to_code"),
    ):
        raise ValidationError("trace_self_link", "a trace link cannot point at itself")
    duplicates = [
        row
        for row in store.all_records(
            "trace_link",
            filters={
                "from_code": str(values.get("from_code")),
                "to_code": str(values.get("to_code")),
            },
        )
        if row["from_type"] == values.get("from_type")
        and row["to_type"] == values.get("to_type")
        and row["relation"] == values.get("relation")
        and row["status"] == "recorded"
    ]
    if duplicates:
        raise conflict(
            "trace_link_duplicate",
            f"link {values.get('from_code')} -> {values.get('to_code')} "
            f"({values.get('relation')}) already recorded as {duplicates[0]['code']!r}",
        )


def trace_scope(store: Store, code: str) -> dict[str, object]:
    """Every record reachable from a code through trace links.

    Breadth-first by frontier: each level fetches only links touching
    the current frontier through one bound-parameter query, so scope
    cost tracks the reachable set, not the whole link table.
    """
    seen = {code}
    frontier = [code]
    reached: list[dict[str, object]] = []
    while frontier:
        payload = json.dumps(frontier)
        rows = store.conn.execute(
            "SELECT from_code, from_type, to_code, to_type, relation "
            "FROM trace_links WHERE status = 'recorded' AND ("
            "from_code IN (SELECT value FROM json_each(?)) OR "
            "to_code IN (SELECT value FROM json_each(?))) ORDER BY id",
            (payload, payload),
        ).fetchall()
        frontier_set = set(frontier)
        next_frontier: list[str] = []
        for from_code, from_type, to_code, to_type, relation in rows:
            for source, neighbour, kind in (
                (from_code, to_code, to_type),
                (to_code, from_code, from_type),
            ):
                if source in frontier_set and neighbour not in seen:
                    seen.add(neighbour)
                    next_frontier.append(neighbour)
                    reached.append(
                        {
                            "code": neighbour,
                            "type": kind,
                            "via": source,
                            "relation": relation,
                        }
                    )
        frontier = next_frontier
    return {"root": code, "reached": reached, "reached_count": len(reached)}


def safety_summary(store: Store, today: date) -> dict[str, object]:
    results = store.all_records("lab_result")
    checks = store.all_records("haccp_check", filters={"status": "pending"})
    overdue = [
        {
            "code": row["code"],
            "checkpoint": row["checkpoint"],
            "area": row["area"],
            "due_on": row["due_on"],
        }
        for row in checks
        if str(row["due_on"]) < today.isoformat()
    ]
    return merged_summary(
        store,
        {
            "lab_failures": [
                {
                    "code": row["code"],
                    "sample": row["sample"],
                    "analyte": row["analyte"],
                    "result_value": row["result_value"],
                    "limit_value": row["limit_value"],
                }
                for row in results
                if not row["passed"] and row["status"] != "void"
            ],
            "haccp_overdue": overdue,
            "trace_links": len(store.all_records("trace_link")),
        },
        samples="lab_sample",
        recalls="recall_case",
    )


register("lab_result", Hooks(validate=_result_validate))
register(
    "haccp_check",
    Hooks(before_transition=_check_transition, after_transition=_check_after_transition),
)
register("recall_case", Hooks(after_create=_recall_after_create))


def _swab_validate(store: Store, values: Record, existing: Record | None) -> None:
    rlu = int(values.get("rlu") or 0)
    limit = int(values.get("limit_rlu") or 150)
    expected = 1 if rlu <= limit else 0
    if int(values.get("passed") or 0) != expected:
        raise ValidationError(
            "swab_pass_mismatch",
            f"swab reading {rlu} RLU against limit {limit} is "
            f"{'a pass' if expected else 'a fail'}; passed flag disagrees",
        )
    if not expected and not str(values.get("corrective_action") or "").strip():
        raise conflict(
            "swab_corrective_action_required",
            f"failing swab on {values.get('surface')!r} at {rlu} RLU needs a corrective action",
        )


def swab_report(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Failing ATP swabs inside a recent window, newest first."""
    earliest = (today - timedelta(days=within_days)).isoformat()
    rows: list[dict[str, object]] = [
        {
            "code": row["code"],
            "equipment": row["equipment"],
            "surface": row["surface"],
            "swabbed_on": row["swabbed_on"],
            "rlu": row["rlu"],
            "limit_rlu": row["limit_rlu"],
            "corrective_action": row["corrective_action"],
        }
        for row in store.all_records("atp_swab", filters={"status": "recorded"})
        if not row["passed"] and str(row["swabbed_on"]) >= earliest
    ]
    return sorted(rows, key=lambda row: str(row["swabbed_on"]), reverse=True)


register("trace_link", Hooks(validate=_link_validate))

register("atp_swab", Hooks(validate=_swab_validate))
