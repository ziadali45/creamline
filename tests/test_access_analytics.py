"""Access governance analytics: exact credential and token risk figures.

Period 2026-06 ends 2026-06-30; every explicit date is aged from
there. Actor/token creation stamps are the seeding day, so created
cohorts assert zero for the past period and account/lifetime ages
assert counts only, never run-day-dependent values.
"""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses_period

from creamline.domain_access_analytics import access_governance_report
from creamline.store import Store

_ACTOR_FIELDS = (
    "code credential_hash credential_set_on email failed_attempts must_rotate locked_until"
)
_ACTOR_PATCHES = [
    ("ada", "hash-ada", "2025-12-01", "ada@creamery.example", 0, 0, None),
    ("ruth", None, None, "ADA@creamery.example", 4, 1, None),
    ("mia", "hash-mia", "2026-06-10", "mia@creamery.example", 3, 0, "2026-07-02"),
    ("quinn", "hash-quinn", None, None, 1, 0, None),
    ("vic", None, "2026-01-15", "vic@creamery.example", 0, 0, "2026-06-30"),
    ("sam", "hash-sam", "2026-02-01", "sam@creamery.example", 2, 0, None),
]
_TOK_FIELDS = "code owner scope expires_on allowance use_count last_used_on purpose"
_TOKENS = [
    ("tok-read", "mia", "read", "2026-07-15", 100, 85, "2026-06-20", "sync"),
    ("tok-admin", "mia", "admin", None, 0, 0, None, "ops"),
    ("tok-write", "vic", "write", "2026-06-01", 10, 10, "2026-03-01", None),
    ("tok-qa", "quinn", "read", "2026-06-30", 0, 5, "2026-06-29", "lab"),
    ("tok-sam", "sam", "read", "2027-01-01", 50, 45, "2026-06-01", "feed"),
    ("tok-old", "ada", "admin", "2025-01-01", 0, 3, "2025-06-01", "legacy"),
    ("tok-exp", "ruth", "write", "2026-08-15", 200, 10, "2026-04-01", "reports"),
]


def _access_scenario(seeded: SeedStore) -> dict:
    for code, role in (("ruth", "admin"), ("sam", "maker"), ("ola", "viewer")):
        seeded.make("actor", code, display_name=code.title(), role=role)
    for row in _ACTOR_PATCHES:
        patch = dict(zip(_ACTOR_FIELDS.split(), row, strict=True))
        seeded.update(
            "actor", row[0], **{k: v for k, v in patch.items() if k != "code" and v is not None}
        )
    for row in _TOKENS:
        values = dict(zip(_TOK_FIELDS.split(), row, strict=True))
        seeded.make(
            "api_token",
            row[0],
            token_hash=f"digest-{row[0]}",
            **{k: v for k, v in values.items() if k != "code" and v is not None},
        )
    seeded.move("actor", "sam", "suspended")
    seeded.move("actor", "ola", "archived")
    seeded.move("api_token", "tok-old", "revoked")
    return access_governance_report(seeded, "2026-06")


def test_actor_governance_figures(seeded: SeedStore) -> None:
    actors = _access_scenario(seeded)["actors"]
    assert (actors["actors"], actors["active"], actors["active_share_bp"]) == (7, 5, 7143)
    assert {"role": "admin", "status": "active", "count": 2} in actors["by_role_status"]
    assert {"role": "maker", "status": "suspended", "count": 1} in actors["by_role_status"]
    assert (actors["active_admins"], actors["admin_share_of_active_bp"]) == (2, 4000)
    assert actors["single_admin"] is False
    assert actors["admins_without_credential"] == ["ruth"]
    assert (actors["created_in_period"], actors["created_by_role"]) == (0, {})
    assert actors["account_age_days"]["count"] == 5
    assert actors["credential_coverage_bp"] == 6000
    assert actors["without_credential"] == ["ruth", "vic"]
    assert actors["credential_age_days"] == {
        "count": 2,
        "total": 231,
        "mean": 115,
        "median": 115,
        "min": 20,
        "max": 211,
    }
    assert actors["stale_credentials"] == [{"code": "ada", "age_days": 211}]
    assert actors["credential_without_set_date"] == ["quinn"]
    assert actors["set_date_without_credential"] == ["vic"]
    assert actors["credentials_set_in_period"] == 1
    assert actors["must_rotate"] == ["ruth"]
    assert actors["locked_at_period_end"] == [{"code": "mia", "locked_until": "2026-07-02"}]
    assert actors["failed_attempts"] == {
        "count": 5,
        "total": 8,
        "mean": 1,
        "median": 1,
        "min": 0,
        "max": 4,
    }
    assert actors["repeated_failures"] == [
        {"code": "ruth", "failed_attempts": 4},
        {"code": "mia", "failed_attempts": 3},
    ]
    assert actors["without_email"] == ["quinn"]
    assert actors["shared_emails"] == [{"email": "ada@creamery.example", "actors": ["ada", "ruth"]}]
    assert actors["last_login"] is None and actors["credential_rotations"] is None


def test_token_governance_figures(seeded: SeedStore) -> None:
    tokens = _access_scenario(seeded)["tokens"]
    assert (tokens["tokens"], tokens["active"]) == (7, 6)
    assert {"scope": "admin", "status": "revoked", "count": 1} in tokens["by_scope_status"]
    assert tokens["active_by_scope"] == [
        {
            "scope": "admin",
            "tokens": 1,
            "uses": 0,
            "never_used": 1,
            "without_expiry": 1,
            "exhausted": 0,
        },
        {
            "scope": "read",
            "tokens": 3,
            "uses": 135,
            "never_used": 0,
            "without_expiry": 0,
            "exhausted": 0,
        },
        {
            "scope": "write",
            "tokens": 2,
            "uses": 20,
            "never_used": 0,
            "without_expiry": 0,
            "exhausted": 1,
        },
    ]
    assert (tokens["created_in_period"], tokens["created_by_scope"]) == (0, {})
    assert tokens["lifetime_days"]["count"] == 6
    assert tokens["without_expiry_share_bp"] == 1667
    assert {row["code"]: row["days_left"] for row in tokens["expiring_within_30d"]} == {
        "tok-qa": 0,
        "tok-read": 15,
    }
    assert tokens["expired_overdue_days"] == [{"code": "tok-write", "days_overdue": 29}]
    assert tokens["purpose_coverage_bp"] == 8333
    assert (tokens["unlimited_allowance"], tokens["unlimited_share_bp"]) == (2, 3333)
    assert tokens["allowance_utilisation_bp"] == {
        "count": 4,
        "total": 28000,
        "mean": 7000,
        "median": 8750,
        "min": 500,
        "max": 10000,
    }
    assert tokens["near_exhaustion"] == [
        {"code": "tok-read", "utilisation_bp": 8500},
        {"code": "tok-sam", "utilisation_bp": 9000},
    ]
    assert tokens["use_count"] == {
        "count": 6,
        "total": 155,
        "mean": 25,
        "median": 10,
        "min": 0,
        "max": 85,
    }
    assert tokens["total_uses"] == {"read": 135, "admin": 0, "write": 20}
    assert tokens["never_used_share_bp"] == 1667
    assert tokens["days_since_last_use"] == {
        "count": 5,
        "total": 251,
        "mean": 50,
        "median": 29,
        "min": 1,
        "max": 121,
    }
    assert tokens["last_used_in_period"] == 3
    owners = {row["owner"]: row for row in tokens["owners"]}
    assert tokens["owners"][0]["owner"] == "mia"
    assert owners["mia"] == {
        "owner": "mia",
        "role": "maker",
        "status": "active",
        "tokens": 2,
        "elevated": 1,
        "uses": 85,
    }
    assert owners["sam"]["status"] == "suspended"
    assert tokens["top_owner_share_bp"] == 3333
    assert tokens["risk"] == {
        "without_expiry": ["tok-admin"],
        "expired_still_active": ["tok-write"],
        "without_purpose": ["tok-write"],
        "exhausted": ["tok-write"],
        "inactive_owner": ["tok-sam"],
        "owner_missing": [],
        "scope_above_owner": ["tok-admin", "tok-write"],
        "never_used": ["tok-admin"],
        "stale_use": ["tok-write"],
    }
    assert tokens["flagged_tokens"] == ["tok-admin", "tok-sam", "tok-write"]
    assert tokens["flagged_share_bp"] == 5000
    assert tokens["uses_in_period"] is None


def test_governance_empty_and_invalid_period(store: Store) -> None:
    report = access_governance_report(store, "2026-06")
    assert report["actors"]["actors"] == 0
    assert report["actors"]["active_share_bp"] is None
    assert report["actors"]["single_admin"] is False
    assert report["tokens"]["active"] == 0
    assert report["tokens"]["flagged_share_bp"] is None
    assert report["tokens"]["top_owner_share_bp"] is None
    refuses_period(lambda: access_governance_report(store, "2026-13"))


def test_governance_cli(cli_admin: Cli) -> None:
    report = cli_admin.group("access").json("governance", "2026-06")
    assert report["period"] == "2026-06"
    assert report["actors"]["active_admins"] == 1
    assert report["actors"]["single_admin"] is True
    assert report["tokens"]["tokens"] == 0
