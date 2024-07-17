"""Credential hashing/policy and shared-host posture gap reporting."""

from __future__ import annotations

import runpy
import sys

import pytest
from conftest import ADMIN, MAKER, SeedStore, refuses

from creamline.credentials import (
    check_password_policy,
    hash_password,
    set_credential,
    verify_password,
)
from creamline.posture import posture, setup_checklist
from creamline.store import Store


def test_password_hash_roundtrip_and_malformed_stored() -> None:
    stored = hash_password("correct horse battery")
    assert stored.startswith("pbkdf2$")
    assert "correct horse" not in stored
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong horse", stored)
    for malformed in ("", "plain", "pbkdf2$only$three", "scrypt$1$aa$bb", "pbkdf2$NaN$zz$yy"):
        assert not verify_password("anything", malformed)
    # Same password, different salt each time.
    assert hash_password("correct horse battery") != stored


@pytest.mark.parametrize(
    ("password", "strict"),
    [
        ("short", False),
        ("elevenchars", True),
        ("alllowercase1!", True),
        ("NoDigitsHere!", True),
        ("NoSymbol1234", True),
    ],
)
def test_password_policy_refusals(password: str, strict: bool) -> None:
    with refuses("weak_password") as caught:
        check_password_policy(password, strict=strict)
    assert password not in str(caught.value)  # candidate never echoed


def test_password_policy_accepts() -> None:
    check_password_policy("eightchr", strict=False)
    check_password_policy("Str0ng!password", strict=True)


def test_set_credential_clears_failures_and_lock(seeded: SeedStore) -> None:
    seeded.update("actor", MAKER, {"failed_attempts": 4, "locked_until": "2026-12-31"}, ADMIN)
    updated = set_credential(seeded, MAKER, "Str0ng!password", ADMIN, policy="strict")
    assert updated["failed_attempts"] == 0
    assert updated["locked_until"] is None
    assert updated["credential_set_on"] is not None
    assert verify_password("Str0ng!password", str(updated["credential_hash"]))
    with refuses("unknown_actor"):
        set_credential(seeded, "ghost", "Str0ng!password", ADMIN)
    with refuses("weak_password"):
        set_credential(seeded, MAKER, "weak", ADMIN, policy="strict")


def test_posture_names_every_gap_by_default(seeded: SeedStore) -> None:
    report = posture(seeded)
    assert report["active_admins"] == 1
    assert report["ready_for_shared_host"] is False
    gaps = " ".join(report["gaps"])
    assert "strict actors off" in gaps
    assert "credential-required mode off" in gaps
    assert "credential policy is not strict" in gaps


def test_posture_hardened_and_partial_credential_gap(seeded: SeedStore) -> None:
    hardened = dict(strict_actors=True, require_credential=True, credential_policy="strict")
    report = posture(seeded, **hardened)  # type: ignore[arg-type]
    assert report["gaps"] == ["some active actors have no credential set"]
    for code in (ADMIN, MAKER, "quinn", "vic"):
        set_credential(seeded, code, "Str0ng!password", ADMIN, policy="strict")
    report = posture(seeded, **hardened)  # type: ignore[arg-type]
    assert report["gaps"] == []
    assert report["ready_for_shared_host"] is True
    checklist = setup_checklist(seeded, **hardened)  # type: ignore[arg-type]
    assert checklist and all(step["done"] for step in checklist)


def test_posture_no_admin_and_token_without_expiry(store: Store) -> None:
    store.create("actor", MAKER, {"display_name": "Mia", "role": "maker"}, "bootstrap")
    store.create(
        "api_token",
        "tok-1",
        {"owner": MAKER, "token_hash": "f" * 64, "scope": "read", "purpose": "sync"},
        "bootstrap",
    )
    report = posture(store, strict_actors=True, require_credential=True, credential_policy="strict")
    gaps = " ".join(report["gaps"])
    assert "no active admin" in gaps
    assert "api token has no expiry" in gaps
    assert report["active_tokens"] == 1


def test_module_entry_point_help_exits_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["creamline", "--help"])
    with pytest.raises(SystemExit) as caught:
        runpy.run_module("creamline", run_name="__main__")
    assert caught.value.code == 0
