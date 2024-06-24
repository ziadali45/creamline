"""Safety domain rules: lab limits, HACCP completion, recall, trace scope.

A lab result's passed flag must match result against its upper
limit. HACCP completion needs a result, a check date, and a
corrective action on failure; interval checks reschedule through
the shared scheduling mechanics. Opening a recall moves the lot to
recalled atomically. Trace links refuse self-edges and duplicates;
recall scope walks the link graph in both directions from a code.
"""

from __future__ import annotations

from collections import deque
from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.scheduling import schedule_next, stamp_completion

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
    """Every record reachable from a code through trace links, BFS."""
    links = [row for row in store.all_records("trace_link") if row["status"] == "recorded"]
    adjacency: dict[str, list[tuple[str, str, str]]] = {}
    for row in links:
        adjacency.setdefault(str(row["from_code"]), []).append(
            (str(row["to_code"]), str(row["to_type"]), str(row["relation"]))
        )
        adjacency.setdefault(str(row["to_code"]), []).append(
            (str(row["from_code"]), str(row["from_type"]), str(row["relation"]))
        )
    seen = {code}
    queue: deque[str] = deque([code])
    reached: list[dict[str, object]] = []
    while queue:
        current = queue.popleft()
        for neighbour, kind, relation in adjacency.get(current, []):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
                reached.append(
                    {"code": neighbour, "type": kind, "via": current, "relation": relation}
                )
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
    return {
        "samples_by_status": store.count_by_status("lab_sample"),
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
        "recalls_by_status": store.count_by_status("recall_case"),
        "trace_links": len(store.all_records("trace_link")),
    }


register("lab_result", Hooks(validate=_result_validate))
register(
    "haccp_check",
    Hooks(before_transition=_check_transition, after_transition=_check_after_transition),
)
register("recall_case", Hooks(after_create=_recall_after_create))
register("trace_link", Hooks(validate=_link_validate))
