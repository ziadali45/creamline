"""Safety action rules: corrective actions, drills, changeovers.

A corrective action is only closed by verification, and the
verifier is never the owner or the creator — the same segregation
the approval states enforce elsewhere, stated here because the
owner is a field, not the creating actor. A recall drill passes
on evidence (all lots traced, all customers contacted, inside the
target time), not on having been held. Allergen changeovers need
a second pair of eyes for the same reason corrective actions do.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.errors import conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import as_of_report, count_by, pick
from creamline.units import date_of, days_between, ratio_bp

OPEN_ACTION_STATES = ("open", "in_progress", "reopened")


def _corrective_validate(store: Store, values: Record, existing: Record | None) -> None:
    opened = date_of(values.get("opened_on"))
    due = date_of(values.get("due_on"))
    completed = date_of(values.get("completed_on"))
    if opened is not None and due is not None and due < opened:
        raise conflict(
            "corrective_due_before_opened", f"corrective action due {due} before it opened {opened}"
        )
    if opened is not None and completed is not None and completed < opened:
        raise conflict(
            "corrective_completed_before_opened",
            f"corrective action completed {completed} before it opened {opened}",
        )


def _adjust_corrective(
    store: Store, record: Record, actor: str, changes: dict[str, Value], action: str
) -> None:
    """Write corrective-action fields; audit detail is the source code.

    Changes stay explicit at the call site and never carry status:
    lifecycle moves go through transition only.
    """
    store.adjust(
        "corrective_action",
        str(record["code"]),
        changes,
        actor,
        action,
        str(record["source_code"]),
    )


def _corrective_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "completed" and not record["completed_on"]:
        _adjust_corrective(
            store, record, actor, {"completed_on": date.today().isoformat()}, "corrective_completed"
        )
    if target == "verified":
        if actor in (str(record["owner"]), str(record["created_by"])):
            raise conflict(
                "corrective_self_verify",
                f"corrective action {record['code']!r} is owned by "
                f"{record['owner']!r} and created by {record['created_by']!r}; "
                "verification needs a different actor",
            )
        _adjust_corrective(store, record, actor, {"verified_by": actor}, "corrective_verified")
    if target == "reopened":
        _adjust_corrective(
            store,
            record,
            actor,
            {"completed_on": None, "verified_by": None},
            "corrective_reopened",
        )


def _corrective_row(action: Record, today: date) -> dict[str, object]:
    due = date_of(action["due_on"]) or today
    opened = date_of(action["opened_on"]) or today
    is_overdue = due < today
    return {
        **pick(
            action,
            "code",
            "source_type",
            "source_code",
            "owner",
            "severity",
            "status",
            "due_on",
        ),
        "age_days": max(0, days_between(opened, today)),
        "overdue": is_overdue,
        "days_overdue": max(0, days_between(due, today)) if is_overdue else 0,
    }


def corrective_register(store: Store, today: date) -> dict[str, object]:
    """Open corrective actions, overdue first, by severity and owner."""
    rows = [
        _corrective_row(action, today)
        for action in store.all_records("corrective_action")
        if action["status"] in OPEN_ACTION_STATES
    ]
    rows.sort(key=lambda row: (not row["overdue"], str(row["due_on"]), str(row["code"])))
    corrective_register_figures: dict[str, object] = {
        "open": rows,
        "open_count": len(rows),
        "overdue_count": sum(1 for row in rows if row["overdue"]),
        "by_severity": count_by(rows, "severity"),
        "by_owner": count_by(rows, "owner"),
        "critical_open": [row["code"] for row in rows if row["severity"] == "critical"],
    }
    return as_of_report(today, **corrective_register_figures)


def _drill_validate(store: Store, values: Record, existing: Record | None) -> None:
    traced = int(values.get("lots_traced") or 0)
    scope = int(values.get("lots_in_scope") or 0)
    if traced > scope:
        raise conflict(
            "drill_traced_exceeds_scope", f"drill traced {traced} lots from a scope of {scope}"
        )
    contacted = int(values.get("customers_contacted") or 0)
    customers = int(values.get("customers_total") or 0)
    if contacted > customers:
        raise conflict(
            "drill_contacted_exceeds_total",
            f"drill contacted {contacted} customers from a total of {customers}",
        )


def _drill_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "completed":
        return
    if int(record["actual_minutes"] or 0) <= 0:
        raise conflict(
            "drill_no_duration",
            f"recall drill {record['code']!r} cannot complete without an actual duration",
        )
    if int(record["lots_traced"] or 0) == 0:
        raise conflict(
            "drill_nothing_traced",
            f"recall drill {record['code']!r} traced no lots; record the "
            "trace result before completing, even when it is a failure "
            "worth cancelling and rerunning",
        )


def drill_passed(drill: Record) -> bool:
    """Pass means complete trace, complete contact, inside target."""
    return (
        drill["status"] == "completed"
        and int(drill["lots_traced"] or 0) >= int(drill["lots_in_scope"] or 0)
        and int(drill["customers_contacted"] or 0) >= int(drill["customers_total"] or 0)
        and 0 < int(drill["actual_minutes"] or 0) <= int(drill["target_minutes"] or 0)
    )


def drill_report(store: Store) -> dict[str, object]:
    """Completed drill outcomes: pass rate, trace share, time margin."""
    drills = [row for row in store.all_records("recall_drill") if row["status"] == "completed"]
    rows = [
        {
            **pick(row, "code", "scenario", "started_on"),
            **pick(row, "target_minutes", "actual_minutes"),
            "margin_minutes": int(row["target_minutes"] or 0) - int(row["actual_minutes"] or 0),
            **pick(row, "lots_traced", "lots_in_scope"),
            "traced_bp": ratio_bp(int(row["lots_traced"] or 0), int(row["lots_in_scope"] or 1)),
            **pick(row, "customers_contacted", "customers_total"),
            "passed": drill_passed(row),
        }
        for row in drills
    ]
    rows.sort(key=lambda row: (str(row["started_on"]), str(row["code"])))
    passed = sum(1 for row in rows if row["passed"])
    return {
        "drills": rows,
        "completed_count": len(rows),
        "passed_count": passed,
        "pass_rate_bp": ratio_bp(passed, len(rows)) if rows else None,
        "planned_count": store.count_by_status("recall_drill").get("planned", 0),
        "running_count": store.count_by_status("recall_drill").get("running", 0),
    }


register(
    "corrective_action",
    validate=_corrective_validate,
    before_transition=_corrective_before_transition,
)
register("recall_drill", validate=_drill_validate, before_transition=_drill_before_transition)
