"""Password credentials: PBKDF2 hashing, policy, and setting.

Candidates are checked against policy, hashed with a per-credential
salt, and stored only as digests in secret fields. A candidate is
never echoed in errors, logs, or display. Setting a credential
clears failure counters and any lock.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError

if TYPE_CHECKING:
    from creamline.store import Store

_PBKDF2_ROUNDS = 210_000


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
