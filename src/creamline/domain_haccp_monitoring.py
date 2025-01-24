"""HACCP monitoring rules: critical limits, breaches, incidents.

A critical limit is a band with a monitoring interval; a monitoring
record's within-limit flag must match the band arithmetic, and only
a breaching record may open a deviation incident. Recall exercises
and customer notifications carry the same exactness: scope counts
never exceed their totals and acknowledgement never predates the
notice. Reports live in domain_haccp_reports.
"""

from __future__ import annotations

import re

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _limit_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    low = int(values.get("minimum_value") or 0)
    high = int(values.get("maximum_value") or 0)
    if low > high:
        raise ValidationError(
            "critical_limit_band_inverted",
            f"minimum {low} sits above maximum {high} {values.get('unit')}; "
            "no measurement could ever comply",
        )
    if values.get("status") not in (None, "active"):
        return
    rival = first_rival(
        store,
        "critical_limit",
        {
            "checkpoint": values.get("checkpoint"),
            "parameter": values.get("parameter"),
            "status": "active",
        },
        existing,
    )
    if rival is not None:
        raise conflict(
            "critical_limit_already_active",
            f"limit {rival['code']!r} already guards {values.get('parameter')} at "
            f"{values.get('checkpoint')}; supersede it before stating a new band",
        )


def _monitoring_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    recorded_at = str(values.get("recorded_at") or "")
    if not _TIME_RE.match(recorded_at):
        raise ValidationError("monitoring_time_shape", f"recorded_at {recorded_at!r} is not HH:MM")
    limit = store.get("critical_limit", str(values.get("limit")))
    measured = int(values.get("measured_value") or 0)
    inside = int(limit["minimum_value"] or 0) <= measured <= int(limit["maximum_value"] or 0)
    if bool(values.get("within_limit")) != inside:
        verdict = "inside" if inside else "outside"
        raise ValidationError(
            "monitoring_verdict_mismatch",
            f"measured {measured} {limit['unit']} sits {verdict} the "
            f"{limit['minimum_value']}-{limit['maximum_value']} band at "
            f"{limit['checkpoint']}; the flag must say so",
        )
    if limit["status"] == "archived" and existing is None:
        raise conflict(
            "monitoring_archived_limit",
            f"limit {limit['code']!r} is archived; monitor against its successor",
        )


def _incident_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    monitoring = store.get("monitoring_record", str(values.get("monitoring")))
    if monitoring["within_limit"]:
        raise conflict(
            "incident_without_breach",
            f"monitoring record {monitoring['code']!r} sat within its limit; "
            "an incident needs a breaching measurement behind it",
        )
    detected = date_of(values.get("detected_on"))
    recorded = date_of(monitoring["recorded_on"])
    if detected and recorded and detected < recorded:
        raise ValidationError(
            "incident_detected_before_breach",
            f"incident detected {detected} before the breach was recorded {recorded}",
        )
    if values.get("status") == "closed":
        if not str(values.get("root_cause") or "").strip():
            raise ValidationError(
                "incident_root_cause_missing", "closing an incident needs its root cause"
            )
        if not values.get("closed_on"):
            raise ValidationError(
                "incident_closed_on_missing", "a closed incident states when it closed"
            )
    if existing is None:
        rival = first_rival(
            store,
            "deviation_incident",
            {"monitoring": values.get("monitoring")},
            where=lambda row: row["status"] in ("open", "contained", "escalated"),
        )
        if rival is not None:
            raise conflict(
                "incident_already_open",
                f"incident {rival['code']!r} already covers breach {monitoring['code']!r}",
            )


def _incident_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "closed":
        return
    if not str(record.get("root_cause") or "").strip():
        raise ValidationError("incident_root_cause_missing", "record the root cause before closing")
    if not record.get("closed_on"):
        raise ValidationError(
            "incident_closed_on_missing", "stamp closed_on before closing the incident"
        )


def exercise_passed(exercise: Record) -> bool:
    """An exercise passes only on full trace, full reach, inside target."""
    return (
        int(exercise["lots_traced"] or 0) >= int(exercise["lots_total"] or 0)
        and int(exercise["customers_reached"] or 0) >= int(exercise["customers_total"] or 0)
        and 0 < int(exercise["traced_minutes"] or 0) <= int(exercise["target_minutes"] or 0)
    )


def _exercise_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    lots_total = int(values.get("lots_total") or 0)
    lots_traced = int(values.get("lots_traced") or 0)
    if lots_traced > lots_total:
        raise ValidationError(
            "exercise_traced_exceeds_scope",
            f"traced {lots_traced} lots from a scope of {lots_total}",
        )
    customers_total = int(values.get("customers_total") or 0)
    customers_reached = int(values.get("customers_reached") or 0)
    if customers_reached > customers_total:
        raise ValidationError(
            "exercise_reached_exceeds_scope",
            f"reached {customers_reached} customers from a scope of {customers_total}",
        )
    if values.get("status") in ("completed", "failed") and not int(
        values.get("traced_minutes") or 0
    ):
        raise ValidationError(
            "exercise_minutes_missing",
            "a finished exercise states how long tracing actually took",
        )


def _exercise_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "completed" and not exercise_passed(record):
        raise conflict(
            "exercise_not_passed",
            "this exercise missed lots, customers, or the target time; "
            "complete it as failed and review the gaps instead",
        )
    if target == "reviewed" and not str(record.get("gaps_found") or "").strip():
        raise ValidationError(
            "exercise_gaps_missing",
            "reviewing an exercise records the gaps it exposed, or that none were found",
        )


def _notification_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    notified = date_of(values.get("notified_on"))
    acknowledged = date_of(values.get("acknowledged_on"))
    if notified and acknowledged and acknowledged < notified:
        raise ValidationError(
            "notification_acknowledged_before_sent",
            f"acknowledged {acknowledged} before notification on {notified}",
        )
    if values.get("status") == "acknowledged" and not acknowledged:
        raise ValidationError(
            "notification_acknowledged_on_missing",
            "an acknowledged notification states when the customer confirmed",
        )
    if existing is None:
        rival = first_rival(
            store,
            "customer_notification",
            {"recall": values.get("recall"), "customer": values.get("customer")},
            where=lambda row: row["status"] in ("sent", "resent", "acknowledged"),
        )
        if rival is not None:
            raise conflict(
                "notification_already_sent",
                f"notification {rival['code']!r} already covers this customer "
                "for the recall; resend that one if it bounced",
            )


register("critical_limit", validate=_limit_validate)
register("monitoring_record", validate=_monitoring_validate)
register(
    "deviation_incident",
    validate=_incident_validate,
    before_transition=_incident_before_transition,
)
register(
    "recall_exercise",
    validate=_exercise_validate,
    before_transition=_exercise_before_transition,
)
register("customer_notification", validate=_notification_validate)
