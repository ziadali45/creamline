"""Audit activity analytics over the hash-chained mutation log.

The audit command pages entries and audit-verify recomputes the
chain; this report aggregates one period of entries -- volume
against the previous period, who acted, what they touched, when in
the day, and the security events (credential failures and successes,
token uses) recorded as actions. Entry timestamps are UTC, so hour
buckets are UTC and local working hours are undeterminable. Only
mutations are logged: reads, refused dispatches, and failed token
presentations leave no entry, so read volume and refusal rates are
None rather than read as zero. Chain integrity is the existing
verifier's figure, reused, never recomputed here.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline import audit as audit_log
from creamline.declarations import Record
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    count_where,
    distinct_of,
    distribution,
    grouped_by,
    in_period,
    ranked_by,
    ratio_bp_or_none,
    records_by_code,
    share_of,
    sorted_counts,
)
from creamline.units import period_bounds, previous_period

_FIELDS = ("created_at", "actor", "action", "entity", "record_code", "detail", "entry_hash")
_SECURITY_ACTIONS = ("credential_failure", "credential_success", "token_use")
_AUDIT_BASIS = {
    "cohort": "entries whose UTC timestamp falls in the period; "
    "previous period is the calendar month before",
    "hours": "UTC hour buckets; local time is not recorded",
    "dormant": "active registered actors with no period entry; "
    "unregistered names act as local owner in default posture",
    "gaps_none": "read volume, refused dispatches, and failed token "
    "presentations (mutations only are logged)",
}


def _entries(store: Store) -> list[Record]:
    rows = store.conn.execute(
        "SELECT created_at, actor, action, entity, record_code, detail, "
        "entry_hash FROM audit_log ORDER BY id"
    ).fetchall()
    return [dict(zip(_FIELDS, (str(value) for value in row), strict=True)) for row in rows]


def _cells(rows: list[Record], field: str, limit: int | None = None) -> list[dict[str, object]]:
    counts = count_by(rows, field)
    audit_cells: list[dict[str, object]] = [
        {field: value, "entries": count, "share_bp": ratio_bp_or_none(count, len(rows))}
        for value, count in counts.items()
    ]
    ranked = ranked_by(audit_cells, "entries")
    return ranked[:limit] if limit else ranked


def _daily(rows: list[Record], period: str) -> dict[str, object]:
    audit_start, audit_end = period_bounds(period)
    per_day = count_by(rows, lambda row: str(row["created_at"])[:10])
    days = [
        audit_start + timedelta(days=offset) for offset in range((audit_end - audit_start).days + 1)
    ]
    counts = [per_day.get(day.isoformat(), 0) for day in days]
    busiest = max(days, key=lambda day: per_day.get(day.isoformat(), 0)) if rows else None
    return {
        "calendar_days": len(days),
        "active_days": sum(1 for count in counts if count),
        "quiet_days": sum(1 for count in counts if not count),
        "entries_per_day": distribution(counts),
        "busiest_day": (
            {"date": busiest.isoformat(), "entries": per_day[busiest.isoformat()]}
            if busiest is not None
            else None
        ),
        "weekend_entries": sum(
            per_day.get(day.isoformat(), 0) for day in days if day.weekday() >= 5
        ),
    }


def _actor_cells(rows: list[Record], actors: dict[str, Record]) -> list[dict[str, object]]:
    audit_cells: list[dict[str, object]] = [
        {
            "actor": actor,
            "entries": len(held),
            "share_bp": share_of(held, rows),
            "active_days": len({str(row["created_at"])[:10] for row in held}),
            "entities": distinct_of(held, "entity"),
            "first_on": min(str(row["created_at"])[:10] for row in held),
            "last_on": max(str(row["created_at"])[:10] for row in held),
            "role": actors[actor]["role"] if actor in actors else None,
            "status": actors[actor]["status"] if actor in actors else None,
        }
        for actor, held in grouped_by(rows, "actor").items()
    ]
    return ranked_by(audit_cells, "entries")


def _record_cells(rows: list[Record]) -> list[dict[str, object]]:
    groups = grouped_by(rows, lambda row: f"{row['entity']}\x1f{row['record_code']}")
    audit_cells: list[dict[str, object]] = [
        {
            "entity": key.split("\x1f")[0],
            "record_code": key.split("\x1f")[1],
            "entries": len(held),
            "actors": distinct_of(held, "actor"),
            "actions": sorted_counts(held, "action"),
        }
        for key, held in groups.items()
    ]
    return ranked_by(audit_cells, "entries")[:5]


def _security(rows: list[Record]) -> dict[str, object]:
    by_action = grouped_by(rows, "action")
    failures = by_action.get("credential_failure", [])
    token_uses = by_action.get("token_use", [])
    return {
        "counts": {action: len(by_action.get(action, [])) for action in _SECURITY_ACTIONS},
        "share_bp": ratio_bp_or_none(
            sum(len(by_action.get(action, [])) for action in _SECURITY_ACTIONS), len(rows)
        ),
        "failures_by_actor": _cells(failures, "actor"),
        "repeat_failure_actors": sorted(
            actor for actor, held in grouped_by(failures, "actor").items() if len(held) >= 3
        ),
        "token_uses_by_token": _cells(token_uses, "record_code"),
        "actor_record_entries": count_where(rows, "entity", "actor"),
        "token_record_entries": count_where(rows, "entity", "api_token"),
    }


def _timing(rows: list[Record], hours: list[int]) -> dict[str, object]:
    """UTC hour buckets, weekday spread, and the peak hour."""
    weekday = [0] * 7
    for row in rows:
        weekday[date.fromisoformat(str(row["created_at"])[:10]).weekday()] += 1
    hourly = [hours.count(hour) for hour in range(24)]
    peak = max(range(24), key=lambda hour: hourly[hour]) if rows else None
    out_of_hours = sum(1 for hour in hours if hour < 6 or hour >= 22)
    return {
        "hour_buckets": {
            label: sum(hourly[low : low + 6])
            for label, low in (("00-05", 0), ("06-11", 6), ("12-17", 12), ("18-23", 18))
        },
        "hourly_entries": hourly,
        "peak_hour": (
            {
                "hour": peak,
                "entries": hourly[peak],
                "share_bp": ratio_bp_or_none(hourly[peak], len(rows)),
            }
            if peak is not None
            else None
        ),
        "weekday_entries": weekday,
        "weekday_share_bp": [ratio_bp_or_none(count, len(rows)) for count in weekday],
        "out_of_hours": out_of_hours,
        "out_of_hours_share_bp": ratio_bp_or_none(out_of_hours, len(rows)),
    }


def audit_activity_report(store: Store, period: str) -> dict[str, object]:
    """Volume, actors, touched records, timing, and security events."""
    period_bounds(period)
    entries = _entries(store)
    rows = in_period(entries, "created_at", period)
    before = previous_period(period)
    previous = sum(1 for row in entries if str(row["created_at"]).startswith(before))
    actors = records_by_code(store, "actor")
    actor_cells = _actor_cells(rows, actors)
    acted = {str(cell["actor"]) for cell in actor_cells}
    hours = [int(str(row["created_at"])[11:13]) for row in rows]
    legacy = sum(1 for row in entries if not row["entry_hash"])
    with_detail = sum(1 for row in rows if row["detail"])
    audit_sections: dict[str, object] = {
        "entries": len(rows),
        "previous_period": before,
        "previous_entries": previous,
        "delta": len(rows) - previous,
        "delta_bp": ratio_bp_or_none(len(rows) - previous, previous),
        "all_time_entries": len(entries),
        "legacy_rows": legacy,
        "legacy_share_bp": ratio_bp_or_none(legacy, len(entries)),
        "chain": audit_log.verify_chain(store.conn),
        "daily": _daily(rows, period),
        "by_action": _cells(rows, "action"),
        "by_entity": _cells(rows, "entity", limit=10),
        "entities_touched": distinct_of(rows, "entity"),
        "records_touched": len({(str(row["entity"]), str(row["record_code"])) for row in rows}),
        "busiest_records": _record_cells(rows),
        "with_detail": with_detail,
        "with_detail_share_bp": ratio_bp_or_none(with_detail, len(rows)),
        "actors": actor_cells,
        "distinct_actors": len(actor_cells),
        "top_actor_share_bp": actor_cells[0]["share_bp"] if actor_cells else None,
        "top_three_share_bp": ratio_bp_or_none(
            sum(int(str(cell["entries"])) for cell in actor_cells[:3]), len(rows)
        ),
        "unregistered_actors": [cell for cell in actor_cells if cell["role"] is None],
        "dormant_active_actors": sorted(
            code for code, row in actors.items() if row["status"] == "active" and code not in acted
        ),
        "inactive_actors_who_acted": sorted(
            str(cell["actor"])
            for cell in actor_cells
            if cell["status"] is not None and cell["status"] != "active"
        ),
        "timing": _timing(rows, hours),
        "security": _security(rows),
        "read_volume": None,
        "refused_dispatches": None,
    }
    return analytics_report(period, _AUDIT_BASIS, audit_sections)
