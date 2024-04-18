"""Actor attribution, credentials, scoped tokens, security posture.

Default posture is attribution, not authentication: on a single
operator machine an unregistered actor name is recorded as the
local owner so the audit trail stays meaningful without ceremony.
Shared hosts turn on strict actors (registered names only),
credential-required mode (PBKDF2 password verified per mutation),
or scoped API tokens. SECURITY.md states this contract plainly;
the posture report names whichever gaps remain open.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline import audit as audit_log
from creamline.declarations import Record
from creamline.errors import PermissionDeniedError, ValidationError

if TYPE_CHECKING:
    from creamline.store import Store

ROLES = ("admin", "manager", "maker", "qa", "viewer")
CATEGORIES = ("read", "write", "admin")
ROLE_CATEGORIES: dict[str, frozenset[str]] = {
    "admin": frozenset({"read", "write", "admin"}),
    "manager": frozenset({"read", "write"}),
    "maker": frozenset({"read", "write"}),
    "qa": frozenset({"read", "write"}),
    "viewer": frozenset({"read"}),
}
_CATEGORY_RANK = {"read": 0, "write": 1, "admin": 2}
_PBKDF2_ROUNDS = 210_000
MAX_FAILED_ATTEMPTS = 5


@dataclass(frozen=True)
class Actor:
    name: str
    role: str
    scope: str | None = None
    via_token: bool = False
    registered: bool = True
    token_code: str | None = None

    def may(self, category: str) -> bool:
        if category not in ROLE_CATEGORIES.get(self.role, frozenset()):
            return False
        if self.scope is not None:
            return _CATEGORY_RANK[category] <= _CATEGORY_RANK[self.scope]
        return True


def require_category(actor: Actor, category: str) -> None:
    if category not in CATEGORIES:
        raise ValidationError("unknown_category", f"unknown command category {category!r}")
    if not actor.may(category):
        scope = f" with token scope {actor.scope}" if actor.scope else ""
        raise PermissionDeniedError(
            "permission_denied",
            f"actor {actor.name} (role {actor.role}{scope}) may not run {category} commands",
        )


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2${_PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2":
        return False
    try:
        rounds = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    return hmac.compare_digest(digest, expected)


def check_password_policy(password: str, *, strict: bool) -> None:
    """Refuse weak passwords; the candidate is never echoed back."""
    minimum = 12 if strict else 8
    if len(password) < minimum:
        raise ValidationError("weak_password", f"password must be at least {minimum} characters")
    if strict:
        classes = [
            any(ch.islower() for ch in password),
            any(ch.isupper() for ch in password),
            any(ch.isdigit() for ch in password),
            any(not ch.isalnum() for ch in password),
        ]
        if sum(classes) < 4:
            raise ValidationError(
                "weak_password",
                "strict policy needs lower, upper, digit, and symbol characters",
            )


def token_digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def issue_token(
    store: Store,
    code: str,
    owner: str,
    scope: str,
    actor: str,
    expires_on: str | None = None,
    allowance: int = 0,
    purpose: str | None = None,
) -> str:
    """Create a scoped token; the secret is returned exactly once.

    Only its SHA-256 digest is stored, in a secret field excluded
    from display and export. ``allowance`` 0 means unlimited use.
    """
    if scope not in CATEGORIES:
        raise ValidationError("invalid_scope", f"token scope must be one of {CATEGORIES}")
    secret = secrets.token_urlsafe(32)
    store.create(
        "api_token",
        code,
        {
            "owner": owner,
            "token_hash": token_digest(secret),
            "scope": scope,
            "expires_on": expires_on,
            "allowance": allowance,
            "use_count": 0,
            "purpose": purpose,
        },
        actor,
    )
    return f"cl_{code}_{secret}"


def _resolve_token(store: Store, presented: str, today: date) -> Actor:
    parts = presented.split("_", 2)
    if len(parts) != 3 or parts[0] != "cl" or not parts[1] or not parts[2]:
        raise PermissionDeniedError("token_invalid", "api token is malformed")
    code, secret = parts[1], parts[2]
    record = store.find("api_token", code)
    if record is None or not hmac.compare_digest(
        token_digest(secret), str(record["token_hash"] or "")
    ):
        raise PermissionDeniedError("token_invalid", "api token is not recognised")
    if str(record["status"]) != "active":
        raise PermissionDeniedError(
            "token_inactive", f"api token {code!r} is {record['status']}, not active"
        )
    expires = record["expires_on"]
    if expires and str(expires) < today.isoformat():
        raise PermissionDeniedError("token_expired", f"api token {code!r} expired {expires}")
    allowance = int(record["allowance"] or 0)
    used = int(record["use_count"] or 0)
    if allowance and used >= allowance:
        raise PermissionDeniedError(
            "token_allowance", f"api token {code!r} has used its allowance of {allowance}"
        )
    owner = store.find("actor", str(record["owner"]))
    if owner is None or str(owner["status"]) != "active":
        raise PermissionDeniedError(
            "token_owner_inactive", f"api token {code!r} owner is not an active actor"
        )
    return Actor(
        name=str(owner["code"]),
        role=str(owner["role"]),
        scope=str(record["scope"]),
        token_code=code,
        via_token=True,
    )


def record_token_use(store: Store, actor: Actor) -> None:
    """Consume one token use after the category gate has passed.

    Verification alone does not consume allowance: a dispatch the
    token's scope refuses must not burn the integration's budget.
    """
    if actor.token_code is None:
        return
    with store.transaction():
        store.conn.execute(
            "UPDATE api_tokens SET use_count = use_count + 1, last_used_on = ? WHERE code = ?",
            (date.today().isoformat(), actor.token_code),
        )
        audit_log.append_entry(store.conn, actor.name, "token_use", "api_token", actor.token_code)


def _check_credential(store: Store, record: Record, password: str | None) -> None:
    stored = str(record.get("credential_hash") or "")
    if not stored:
        raise PermissionDeniedError(
            "credential_not_set",
            f"actor {record['code']} has no credential set; set one before "
            "credential-required mode can accept mutations",
        )
    locked_until = record.get("locked_until")
    if locked_until and str(locked_until) >= date.today().isoformat():
        raise PermissionDeniedError(
            "credential_locked", f"actor {record['code']} is locked until {locked_until}"
        )
    if not password:
        raise PermissionDeniedError(
            "credential_required", "credential-required mode needs the actor password"
        )
    if not verify_password(password, stored):
        attempts = int(record.get("failed_attempts") or 0) + 1
        locked = (
            (date.today() + timedelta(days=1)).isoformat()
            if attempts >= MAX_FAILED_ATTEMPTS
            else None
        )
        with store.transaction():
            store.conn.execute(
                "UPDATE actors SET failed_attempts = ?, "
                "locked_until = COALESCE(?, locked_until) WHERE code = ?",
                (attempts, locked, str(record["code"])),
            )
        raise PermissionDeniedError("credential_invalid", "actor password did not verify")
    if int(record.get("failed_attempts") or 0):
        with store.transaction():
            store.conn.execute(
                "UPDATE actors SET failed_attempts = 0 WHERE code = ?",
                (str(record["code"]),),
            )


def resolve_actor(
    store: Store,
    name: str,
    *,
    strict_actors: bool = False,
    require_credential: bool = False,
    password: str | None = None,
    token: str | None = None,
    today: date | None = None,
) -> Actor:
    """Resolve the acting identity under the configured posture.

    A presented token always wins and is always verified. With no
    actors registered yet, the caller is the bootstrap owner so the
    first admin can be created. After bootstrap, an unregistered
    name is the local owner in default posture and a refusal in
    strict posture.
    """
    if token:
        return _resolve_token(store, token, today or date.today())
    actor_name = name.strip() or "owner"
    record = store.find("actor", actor_name)
    if record is None:
        registered = store.count_by_status("actor")
        if sum(registered.values()) == 0:
            return Actor(name=actor_name, role="admin", registered=False)
        if strict_actors:
            raise PermissionDeniedError(
                "unknown_actor",
                f"actor {actor_name!r} is not registered and strict-actor mode is on",
            )
        return Actor(name=actor_name, role="admin", registered=False)
    if str(record["status"]) != "active":
        raise PermissionDeniedError(
            "actor_inactive", f"actor {actor_name!r} is {record['status']}, not active"
        )
    if require_credential:
        _check_credential(store, record, password)
    return Actor(name=actor_name, role=str(record["role"]))


def set_credential(
    store: Store, code: str, candidate: str, actor: str, *, policy: str = ""
) -> Record:
    """Set an actor password under the configured policy.

    The candidate is checked, hashed with PBKDF2, and stored only
    as a digest in a secret field; it is never echoed. Setting a
    credential clears failure counters and any lock.
    """
    check_password_policy(candidate, strict=policy == "strict")
    record = store.find("actor", code)
    if record is None:
        raise ValidationError("unknown_actor", f"actor {code!r} is not registered")
    updated = store.update(
        "actor",
        code,
        {
            "credential_hash": hash_password(candidate),
            "credential_set_on": date.today().isoformat(),
            "failed_attempts": 0,
            "locked_until": None,
            "must_rotate": 0,
        },
        actor,
    )
    return updated
