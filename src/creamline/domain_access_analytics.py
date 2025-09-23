"""Access governance analytics: credential and token risk at period end.

The summary counts actors and tokens and the posture report names
configuration gaps; this report measures the register itself as it
stands at the period end, with period cohorts (actors created,
credentials set, tokens issued) beside it. A token is usable through
its expiry date and refused after it, matching token resolution, so
an active token expiring before the period end is already dead
weight and one expiring on the end date has zero days left. Token
use history is a count plus a last-used date only, so uses inside
the period are undeterminable and stated None; actors record no
last login and credentials no rotation history, likewise None.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_access import status_cells
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    ranked_by,
    ratio_bp_or_none,
    records_by_code,
    sum_by,
)
from creamline.units import date_of, period_bounds

_BASIS = {
    "snapshot": "register as it stands, aged at the period end; "
    "created/set/issued cohorts are dated inside the period",
    "expiry": "usable through expires_on, refused after; expired "
    "still-active means expires_on before the period end",
    "stale": "credential older than 180 days, token unused or last "
    "used over 90 days before the period end",
    "mismatch": "admin-scope token owned by a non-admin, or write/"
    "admin-scope token owned by a viewer",
    "gaps_none": "last login (not recorded), credential rotations "
    "(only the latest set date), token uses in period (count plus "
    "last-used date only), failed-attempt times",
}


def _num(row: Mapping[str, object], field: str) -> int:
    return int(str(row.get(field) or 0))


def _day(value: object) -> date | None:
    return date_of(str(value)[:10]) if value else None


def _codes(rows: list[Record], keep: Callable[[Record], bool]) -> list[str]:
    return sorted(str(row["code"]) for row in rows if keep(row))


def _aged(rows: list[Record], field: str, end: date, label: str) -> list[dict[str, object]]:
    return ranked_by(
        [
            {"code": row["code"], label: (end - day).days}
            for row in rows
            if (day := _day(row[field])) is not None
        ],
        label,
    )


def _actor_section(actors: list[Record], period: str, end: date) -> dict[str, object]:
    active = [row for row in actors if row["status"] == "active"]
    admins = [row for row in active if row["role"] == "admin"]
    credentialed = [row for row in active if row["credential_hash"]]
    ages = _aged(credentialed, "credential_set_on", end, "age_days")
    emails = grouped_by(
        [row for row in active if row["email"]], lambda row: str(row["email"]).lower()
    )
    created = [row for row in actors if str(row["created_at"]).startswith(period)]
    return {
        "actors": len(actors),
        "by_role_status": status_cells(actors, "role"),
        "active": len(active),
        "active_share_bp": ratio_bp_or_none(len(active), len(actors)),
        "active_admins": len(admins),
        "admin_share_of_active_bp": ratio_bp_or_none(len(admins), len(active)),
        "single_admin": len(admins) == 1,
        "admins_without_credential": _codes(admins, lambda row: not row["credential_hash"]),
        "created_in_period": len(created),
        "created_by_role": dict(sorted(count_by(created, "role").items())),
        "account_age_days": distribution(
            (end - day).days for row in active if (day := _day(row["created_at"])) is not None
        ),
        "credential_coverage_bp": ratio_bp_or_none(len(credentialed), len(active)),
        "without_credential": _codes(active, lambda row: not row["credential_hash"]),
        "credential_age_days": distribution(int(str(row["age_days"])) for row in ages),
        "stale_credentials": [row for row in ages if int(str(row["age_days"])) > 180],
        "credential_without_set_date": _codes(
            credentialed, lambda row: not row["credential_set_on"]
        ),
        "set_date_without_credential": _codes(
            active, lambda row: bool(row["credential_set_on"]) and not row["credential_hash"]
        ),
        "credentials_set_in_period": sum(
            1 for row in active if str(row["credential_set_on"] or "").startswith(period)
        ),
        "must_rotate": _codes(active, lambda row: bool(_num(row, "must_rotate"))),
        "locked_at_period_end": [
            {"code": row["code"], "locked_until": row["locked_until"]}
            for row in active
            if (until := _day(row["locked_until"])) is not None and until > end
        ],
        "failed_attempts": distribution(_num(row, "failed_attempts") for row in active),
        "repeated_failures": ranked_by(
            [
                {"code": row["code"], "failed_attempts": _num(row, "failed_attempts")}
                for row in active
                if _num(row, "failed_attempts") >= 3
            ],
            "failed_attempts",
        ),
        "without_email": _codes(active, lambda row: not row["email"]),
        "shared_emails": [
            {"email": email, "actors": sorted(str(row["code"]) for row in rows)}
            for email, rows in sorted(emails.items())
            if len(rows) > 1
        ],
        "last_login": None,
        "credential_rotations": None,
    }


def _scope_cells(active: list[Record]) -> list[dict[str, object]]:
    groups = grouped_by(active, "scope")
    return [
        {
            "scope": scope,
            "tokens": len(rows),
            "uses": sum(_num(row, "use_count") for row in rows),
            "never_used": sum(1 for row in rows if not _num(row, "use_count")),
            "without_expiry": sum(1 for row in rows if not row["expires_on"]),
            "exhausted": sum(
                1
                for row in rows
                if _num(row, "allowance") and _num(row, "use_count") >= _num(row, "allowance")
            ),
        }
        for scope, rows in sorted(groups.items())
    ]


def _owner_rows(active: list[Record], owners: dict[str, Record]) -> list[dict[str, object]]:
    groups = grouped_by(active, "owner")
    rows: list[dict[str, object]] = [
        {
            "owner": owner,
            "role": owners[owner]["role"] if owner in owners else None,
            "status": owners[owner]["status"] if owner in owners else None,
            "tokens": len(held),
            "elevated": sum(1 for row in held if row["scope"] in ("write", "admin")),
            "uses": sum(_num(row, "use_count") for row in held),
        }
        for owner, held in groups.items()
    ]
    return ranked_by(rows, "tokens")


def _token_section(
    tokens: list[Record], owners: dict[str, Record], period: str, end: date
) -> dict[str, object]:
    active = [row for row in tokens if row["status"] == "active"]
    finite = [row for row in active if _num(row, "allowance")]
    utilisation = {
        str(row["code"]): ratio_bp_or_none(_num(row, "use_count"), _num(row, "allowance"))
        for row in finite
    }
    last_used = _aged(active, "last_used_on", end, "days_since_use")
    created = [row for row in tokens if str(row["created_at"]).startswith(period)]
    horizon = end + timedelta(days=30)
    risk: dict[str, list[str]] = {
        "without_expiry": _codes(active, lambda row: not row["expires_on"]),
        "expired_still_active": _codes(
            active, lambda row: (day := _day(row["expires_on"])) is not None and day < end
        ),
        "without_purpose": _codes(active, lambda row: not str(row["purpose"] or "").strip()),
        "exhausted": _codes(finite, lambda row: _num(row, "use_count") >= _num(row, "allowance")),
        "inactive_owner": _codes(
            active,
            lambda row: (
                str(row["owner"]) in owners and owners[str(row["owner"])]["status"] != "active"
            ),
        ),
        "owner_missing": _codes(active, lambda row: str(row["owner"]) not in owners),
        "scope_above_owner": _codes(
            active,
            lambda row: (
                str(row["owner"]) in owners
                and (
                    (row["scope"] == "admin" and owners[str(row["owner"])]["role"] != "admin")
                    or (row["scope"] != "read" and owners[str(row["owner"])]["role"] == "viewer")
                )
            ),
        ),
        "never_used": _codes(active, lambda row: not _num(row, "use_count")),
        "stale_use": sorted(
            str(row["code"]) for row in last_used if int(str(row["days_since_use"])) > 90
        ),
    }
    flagged = sorted({code for codes in risk.values() for code in codes})
    owner_rows = _owner_rows(active, owners)
    return {
        "tokens": len(tokens),
        "by_scope_status": status_cells(tokens, "scope"),
        "active": len(active),
        "active_by_scope": _scope_cells(active),
        "created_in_period": len(created),
        "created_by_scope": dict(sorted(count_by(created, "scope").items())),
        "lifetime_days": distribution(
            (expiry - made).days
            for row in tokens
            if (expiry := _day(row["expires_on"])) is not None
            and (made := _day(row["created_at"])) is not None
        ),
        "without_expiry_share_bp": ratio_bp_or_none(len(risk["without_expiry"]), len(active)),
        "expiring_within_30d": [
            {"code": row["code"], "days_left": (day - end).days, "scope": row["scope"]}
            for row in active
            if (day := _day(row["expires_on"])) is not None and end <= day <= horizon
        ],
        "expired_overdue_days": ranked_by(
            [
                {"code": row["code"], "days_overdue": (end - day).days}
                for row in active
                if (day := _day(row["expires_on"])) is not None and day < end
            ],
            "days_overdue",
        ),
        "purpose_coverage_bp": ratio_bp_or_none(
            len(active) - len(risk["without_purpose"]), len(active)
        ),
        "unlimited_allowance": len(active) - len(finite),
        "unlimited_share_bp": ratio_bp_or_none(len(active) - len(finite), len(active)),
        "allowance_utilisation_bp": distribution(
            value for value in utilisation.values() if value is not None
        ),
        "near_exhaustion": [
            {"code": code, "utilisation_bp": value}
            for code, value in sorted(utilisation.items())
            if value is not None and 8000 <= value < 10000
        ],
        "use_count": distribution(_num(row, "use_count") for row in active),
        "total_uses": sum_by(active, "scope", lambda row: _num(row, "use_count")),
        "never_used_share_bp": ratio_bp_or_none(len(risk["never_used"]), len(active)),
        "days_since_last_use": distribution(int(str(row["days_since_use"])) for row in last_used),
        "last_used_in_period": sum(
            1 for row in active if str(row["last_used_on"] or "").startswith(period)
        ),
        "owners": owner_rows,
        "top_owner_share_bp": ratio_bp_or_none(
            int(str(owner_rows[0]["tokens"])) if owner_rows else 0, len(active)
        ),
        "risk": risk,
        "flagged_tokens": flagged,
        "flagged_share_bp": ratio_bp_or_none(len(flagged), len(active)),
        "uses_in_period": None,
    }


def access_governance_report(store: Store, period: str) -> dict[str, object]:
    """Credential, lockout, and token-risk figures for one period."""
    _start, end = period_bounds(period)
    actors = store.all_records("actor")
    tokens = store.all_records("api_token")
    return period_report(
        period,
        basis=_BASIS,
        actors=_actor_section(actors, period, end),
        tokens=_token_section(tokens, records_by_code(store, "actor"), period, end),
    )
