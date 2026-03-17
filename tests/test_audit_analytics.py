"""Audit activity analytics: exact figures over a dated entry table.

Entries are appended through the real hash-chaining writer with its
clock monkeypatched to each scenario stamp, so the chain the report
verifies is genuine. Actor setup mutations stamp the run day, outside
the June period, and count only in the all-time and chain figures.
"""

from __future__ import annotations

import pytest
from conftest import Cli, refuses_period

from creamline import audit as audit_log
from creamline.domain_audit_analytics import audit_activity_report
from creamline.store import Store

_FIELDS = "stamp actor action entity code detail"
_ENTRIES = [
    ("2026-05-20T09:00:00Z", "ada", "create", "customer", "deli", ""),
    ("2026-05-21T09:30:00Z", "mia", "update", "customer", "deli", "name"),
    ("2026-06-01T08:00:00Z", "ada", "create", "customer", "deli", ""),
    ("2026-06-01T09:00:00Z", "ada", "update", "customer", "deli", "email"),
    ("2026-06-01T23:00:00Z", "mia", "credential_failure", "actor", "mia", "attempt 1"),
    ("2026-06-02T03:00:00Z", "mia", "credential_failure", "actor", "mia", "attempt 2"),
    ("2026-06-02T10:00:00Z", "mia", "credential_failure", "actor", "mia", "attempt 3"),
    ("2026-06-02T11:00:00Z", "mia", "credential_success", "actor", "mia", ""),
    ("2026-06-03T12:00:00Z", "quinn", "token_use", "api_token", "tok-qa", ""),
    ("2026-06-03T13:00:00Z", "quinn", "token_use", "api_token", "tok-qa", ""),
    ("2026-06-03T14:00:00Z", "owner", "create", "supplier", "hill", ""),
    ("2026-06-06T10:00:00Z", "sam", "update", "customer", "cafe", "email"),
    ("2026-06-07T22:00:00Z", "ada", "transition", "invoice", "inv-1", "issued"),
    ("2026-06-07T23:00:00Z", "ada", "update", "invoice", "inv-1", "note"),
]


def _audit_scenario(store: Store, monkeypatch: pytest.MonkeyPatch) -> dict:
    for code, role in (
        ("ada", "admin"),
        ("mia", "maker"),
        ("quinn", "qa"),
        ("vic", "viewer"),
        ("sam", "maker"),
    ):
        store.create("actor", code, {"display_name": code.title(), "role": role}, "bootstrap")
    store.transition("actor", "sam", "suspended", "ada")
    for row in _ENTRIES:
        entry = dict(zip(_FIELDS.split(), row, strict=True))
        monkeypatch.setattr(audit_log, "now_iso", lambda stamp=entry["stamp"]: stamp)
        audit_log.append_entry(
            store.conn,
            entry["actor"],
            entry["action"],
            entry["entity"],
            entry["code"],
            entry["detail"],
        )
    return audit_activity_report(store, "2026-06")


def test_audit_volume_and_timing(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    report = _audit_scenario(store, monkeypatch)
    assert (report["entries"], report["previous_entries"]) == (12, 2)
    assert report["previous_period"] == "2026-05"
    assert (report["delta"], report["delta_bp"]) == (10, 50000)
    assert (report["all_time_entries"], report["legacy_rows"]) == (20, 0)
    assert report["legacy_share_bp"] == 0
    assert report["chain"] == {
        "ok": True,
        "checked": 20,
        "legacy_rows": 0,
        "first_break_id": None,
    }
    daily = report["daily"]
    assert (daily["calendar_days"], daily["active_days"], daily["quiet_days"]) == (30, 5, 25)
    assert daily["entries_per_day"] == {
        "count": 30,
        "total": 12,
        "mean": 0,
        "median": 0,
        "min": 0,
        "max": 3,
    }
    assert daily["busiest_day"] == {"date": "2026-06-01", "entries": 3}
    assert daily["weekend_entries"] == 3
    timing = report["timing"]
    assert timing["hour_buckets"] == {"00-05": 1, "06-11": 5, "12-17": 3, "18-23": 3}
    assert (timing["out_of_hours"], timing["out_of_hours_share_bp"]) == (4, 3333)
    assert timing["weekday_entries"] == [3, 3, 3, 0, 0, 1, 2]
    assert timing["weekday_share_bp"] == [2500, 2500, 2500, 0, 0, 833, 1667]
    assert timing["peak_hour"] == {"hour": 10, "entries": 2, "share_bp": 1667}
    assert sum(timing["hourly_entries"]) == 12
    assert timing["hourly_entries"][23] == 2 and timing["hourly_entries"][0] == 0
    assert (report["with_detail"], report["with_detail_share_bp"]) == (7, 5833)
    assert report["read_volume"] is None and report["refused_dispatches"] is None


def test_audit_actors_records_and_security(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    report = _audit_scenario(store, monkeypatch)
    by_action = {row["action"]: (row["entries"], row["share_bp"]) for row in report["by_action"]}
    assert by_action == {
        "create": (2, 1667),
        "update": (3, 2500),
        "credential_failure": (3, 2500),
        "credential_success": (1, 833),
        "token_use": (2, 1667),
        "transition": (1, 833),
    }
    by_entity = {row["entity"]: row["entries"] for row in report["by_entity"]}
    assert by_entity == {"actor": 4, "customer": 3, "api_token": 2, "invoice": 2, "supplier": 1}
    assert (report["entities_touched"], report["records_touched"]) == (5, 6)
    busiest = report["busiest_records"]
    assert [row["record_code"] for row in busiest] == ["mia", "deli", "tok-qa", "inv-1", "hill"]
    assert busiest[0] == {
        "entity": "actor",
        "record_code": "mia",
        "entries": 4,
        "actors": 1,
        "actions": {"credential_failure": 3, "credential_success": 1},
    }
    actors = {row["actor"]: row for row in report["actors"]}
    assert actors["ada"] == {
        "actor": "ada",
        "entries": 4,
        "share_bp": 3333,
        "active_days": 2,
        "entities": 2,
        "first_on": "2026-06-01",
        "last_on": "2026-06-07",
        "role": "admin",
        "status": "active",
    }
    assert (actors["mia"]["share_bp"], actors["quinn"]["entries"]) == (3333, 2)
    assert report["distinct_actors"] == 5
    assert (report["top_actor_share_bp"], report["top_three_share_bp"]) == (3333, 8333)
    assert [row["actor"] for row in report["unregistered_actors"]] == ["owner"]
    assert report["dormant_active_actors"] == ["vic"]
    assert report["inactive_actors_who_acted"] == ["sam"]
    security = report["security"]
    assert security["counts"] == {
        "credential_failure": 3,
        "credential_success": 1,
        "token_use": 2,
    }
    assert security["share_bp"] == 5000
    assert security["failures_by_actor"] == [{"actor": "mia", "entries": 3, "share_bp": 10000}]
    assert security["repeat_failure_actors"] == ["mia"]
    assert security["token_uses_by_token"] == [
        {"record_code": "tok-qa", "entries": 2, "share_bp": 10000}
    ]
    assert (security["actor_record_entries"], security["token_record_entries"]) == (4, 2)


def test_audit_empty_and_invalid_period(store: Store) -> None:
    report = audit_activity_report(store, "2026-06")
    assert (report["entries"], report["previous_entries"], report["delta_bp"]) == (0, 0, None)
    assert report["daily"]["busiest_day"] is None
    assert report["top_actor_share_bp"] is None
    assert report["chain"]["ok"] is True and report["chain"]["checked"] == 0
    refuses_period(lambda: audit_activity_report(store, "June 2026"))


def test_audit_activity_cli(cli_admin: Cli) -> None:
    report = cli_admin.group("system").json("audit-activity", "2026-06")
    assert report["entries"] == 0
    assert report["dormant_active_actors"] == ["ada", "mia", "quinn", "vic"]
