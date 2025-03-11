"""Store contract: validation, versioning, transitions, audit, paging."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest
from conftest import ADMIN, MAKER, refuses

from creamline import audit as audit_log
from creamline.errors import ConflictError, NotFoundError, TransitionError, ValidationError
from creamline.store import Store


def test_create_get_and_defaults(seeded: Store) -> None:
    record = seeded.get("actor", ADMIN)
    assert record["role"] == "admin"
    assert record["status"] == "active"
    assert record["version"] == 1
    assert record["failed_attempts"] == 0
    assert seeded.find("actor", "nobody") is None
    with pytest.raises(NotFoundError) as caught:
        seeded.get("actor", "nobody")
    assert caught.value.exit_status == 1


def test_create_refusals(seeded: Store) -> None:
    with pytest.raises(ConflictError) as caught:
        seeded.create("actor", ADMIN, {"display_name": "Again", "role": "viewer"}, ADMIN)
    assert caught.value.code == "duplicate_code"
    with refuses("invalid_choice"):
        seeded.create("actor", "x1", {"display_name": "X", "role": "superuser"}, ADMIN)
    with refuses("unknown_field"):
        seeded.create("actor", "x2", {"display_name": "X", "role": "viewer", "nope": 1}, ADMIN)
    with refuses("missing_field"):
        seeded.create("actor", "x3", {"role": "viewer"}, ADMIN)
    with refuses("missing_code"):
        seeded.create("actor", "  ", {"display_name": "X", "role": "viewer"}, ADMIN)
    # bool is not an int, float is never a quantity
    with refuses("invalid_integer"):
        seeded.create(
            "actor",
            "x4",
            {"display_name": "X", "role": "viewer", "failed_attempts": True},
            ADMIN,
        )
    with refuses("invalid_integer"):
        seeded.create(
            "actor",
            "x5",
            {"display_name": "X", "role": "viewer", "failed_attempts": 1.5},  # type: ignore[dict-item]
            ADMIN,
        )


def test_reference_must_exist(seeded: Store) -> None:
    with pytest.raises(ValidationError) as caught:
        seeded.create(
            "api_token",
            "t1",
            {"owner": "ghost", "token_hash": "abc", "scope": "read", "purpose": "sync"},
            ADMIN,
        )
    assert "ghost" in str(caught.value)


def test_update_versioning_and_status_guard(seeded: Store) -> None:
    updated = seeded.update("actor", MAKER, email="mia@example.org", actor=ADMIN)
    assert updated["version"] == 2
    assert updated["email"] == "mia@example.org"
    with pytest.raises(ConflictError) as caught:
        seeded.update("actor", MAKER, email="x@y.z", actor=ADMIN, expected_version=1)
    assert caught.value.code == "version_conflict"
    with pytest.raises(ValidationError) as caught:
        seeded.update("actor", MAKER, status="archived", actor=ADMIN)
    assert caught.value.code == "status_via_transition"
    unchanged = seeded.update("actor", MAKER, actor=ADMIN)
    assert unchanged["version"] == 2  # no-op update does not bump


def test_transition_rules_and_last_admin(seeded: Store) -> None:
    suspended = seeded.transition("actor", MAKER, "suspended", ADMIN)
    assert suspended["status"] == "suspended"
    with pytest.raises(TransitionError):
        seeded.transition("actor", MAKER, "suspended", ADMIN)
    with refuses("invalid_status"):
        seeded.transition("actor", MAKER, "deleted", ADMIN)
    seeded.transition("actor", MAKER, "archived", ADMIN)
    with pytest.raises(TransitionError) as caught:
        seeded.transition("actor", MAKER, "active", ADMIN)
    assert "final" in str(caught.value)
    with pytest.raises(ConflictError) as caught:
        seeded.transition("actor", ADMIN, "suspended", ADMIN)
    assert caught.value.code == "last_admin"


def test_audit_chain_and_tamper_detection(seeded: Store) -> None:
    seeded.update("actor", MAKER, email="mia@example.org", actor=ADMIN)
    report = audit_log.verify_chain(seeded.conn)
    assert report["ok"] is True
    assert int(report["checked"]) >= 5
    entries, total = audit_log.list_entries(seeded.conn, limit=2, offset=0)
    assert len(entries) == 2 and total >= 5
    with refuses("invalid_limit"):
        audit_log.list_entries(seeded.conn, limit=0)
    with refuses("invalid_limit"):
        audit_log.list_entries(seeded.conn, limit=1001)
    with refuses("invalid_offset"):
        audit_log.list_entries(seeded.conn, offset=-1)
    # Tamper: rewrite history and the chain must name the break.
    seeded.conn.execute("UPDATE audit_log SET actor = 'mallory' WHERE id = 2")
    broken = audit_log.verify_chain(seeded.conn)
    assert broken["ok"] is False
    assert broken["first_break_id"] == 2


def test_listing_filters_search_and_paging(seeded: Store) -> None:
    rows, total = seeded.list_records("actor", filters={"status": "active"})
    assert total == 4 and len(rows) == 4
    rows, total = seeded.list_records("actor", search="mia")
    assert [row["code"] for row in rows] == [MAKER]
    # LIKE wildcards in search text are literal, not patterns.
    rows, total = seeded.list_records("actor", search="%")
    assert total == 0
    rows, total = seeded.list_records("actor", limit=2, offset=3)
    assert len(rows) == 1 and total == 4
    with refuses("invalid_limit"):
        seeded.list_records("actor", limit=0)
    with refuses("unknown_column"):
        seeded.list_records("actor", order_by="password; DROP TABLE actors")
    assert seeded.count_by_status("actor") == {"active": 4, "suspended": 0, "archived": 0}


def test_transaction_rolls_back_as_one(seeded: Store) -> None:
    with pytest.raises(RuntimeError), seeded.transaction():
        seeded.create("actor", "temp", {"display_name": "Temp", "role": "viewer"}, ADMIN)
        raise RuntimeError("boom")
    assert seeded.find("actor", "temp") is None
    report = audit_log.verify_chain(seeded.conn)
    assert report["ok"] is True


def test_health_and_private_permissions(tmp_path: Path) -> None:
    path = tmp_path / "private.db"
    with Store(path) as store:
        health = store.health()
        assert health["ok"] is True
        assert health["schema_version"] == store.schema_version
        assert health["entities"] == len(store.registry.entities)
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    store.close()  # idempotent


def test_token_unbounded_refused(seeded: Store) -> None:
    with pytest.raises(ConflictError) as caught:
        seeded.create(
            "api_token",
            "t9",
            {"owner": ADMIN, "token_hash": "abc", "scope": "read"},
            ADMIN,
        )
    assert caught.value.code == "token_unbounded"


def test_adjust_increments_and_refuses_unknown_columns(store: Store) -> None:
    actor = store.create("actor", "op", {"display_name": "Op", "role": "maker"}, "bootstrap")
    assert actor["version"] == 1
    adjusted = store.adjust("actor", "op", {}, "bootstrap", increments={"failed_attempts": 3})
    assert adjusted["failed_attempts"] == 3
    assert adjusted["version"] == 2
    with pytest.raises(ValidationError) as unknown:
        store.adjust("actor", "op", {"not_a_field": 1}, "bootstrap")
    assert unknown.value.code == "unknown_column"
    with pytest.raises(ValidationError) as bad_status:
        store.adjust("actor", "op", {"status": "vanished"}, "bootstrap")
    assert bad_status.value.code == "invalid_status"
    assert store.get("actor", "op")["status"] == "active"


def test_increment_capped_refuses_past_the_cap(store: Store) -> None:
    store.create("actor", "op", {"display_name": "Op", "role": "maker"}, "bootstrap")
    store.create(
        "api_token",
        "tok",
        {
            "owner": "op",
            "token_hash": "f" * 64,
            "scope": "read",
            "allowance": 2,
            "purpose": "capped regression",
        },
        "bootstrap",
    )
    capped = ("api_token", "tok", "use_count", "allowance", {}, "bootstrap")
    assert store.increment_capped(*capped, action="token_use") is True
    assert store.increment_capped(*capped, action="token_use") is True
    assert store.increment_capped(*capped, action="token_use") is False
    assert store.get("api_token", "tok")["use_count"] == 2
    # Allowance zero means unlimited and never refuses.
    store.adjust("api_token", "tok", {"allowance": 0}, "bootstrap")
    assert store.increment_capped(*capped, action="token_use") is True
    assert store.get("api_token", "tok")["use_count"] == 3


def test_migration_checksum_mismatch_refuses_to_open(tmp_path: Path) -> None:
    import sqlite3

    from creamline.errors import EnvironmentError_

    path = tmp_path / "creamline.db"
    Store(path).close()
    conn = sqlite3.connect(path)
    conn.execute("UPDATE schema_meta SET value = 'bogus' WHERE key = 'migration:1'")
    conn.commit()
    conn.close()
    with pytest.raises(EnvironmentError_) as caught:
        Store(path)
    assert caught.value.code == "migration_checksum"
    assert "migration 1" in str(caught.value)


def test_adjust_cannot_jump_lifecycle_or_enter_approval(store: Store) -> None:
    store.create("customer", "deli", {"name": "Deli Co"}, "bootstrap")
    store.create(
        "sales_order",
        "order-1",
        {"customer": "deli", "ordered_on": "2026-06-01"},
        "bootstrap",
    )
    # draft -> fulfilled skips confirmation: not an edge, not a reversal.
    with pytest.raises(TransitionError) as jump:
        store.adjust("sales_order", "order-1", {"status": "fulfilled"}, "bootstrap")
    assert jump.value.code == "adjust_status_transition"
    assert store.get("sales_order", "order-1")["status"] == "draft"
    # A declared edge is a legitimate system sync.
    synced = store.adjust("sales_order", "order-1", {"status": "confirmed"}, "bootstrap")
    assert synced["status"] == "confirmed"
    # Approval states refuse adjust even along a declared edge;
    # they move through transition() with segregation.
    store.create(
        "quotation",
        "quote-1",
        {"customer": "deli", "quoted_on": "2026-12-01", "valid_until": "2027-07-01"},
        "bootstrap",
    )
    store.create(
        "quotation_line",
        "quote-line-1",
        {
            "quotation": "quote-1",
            "product_name": "cheddar 250g",
            "units": 10,
            "unit_price_cents": 850,
        },
        "bootstrap",
    )
    store.transition("quotation", "quote-1", "sent", "bootstrap")
    with pytest.raises(TransitionError) as approval:
        store.adjust("quotation", "quote-1", {"status": "accepted"}, "someone-else")
    assert approval.value.code == "adjust_status_approval"
    assert store.get("quotation", "quote-1")["status"] == "sent"
    accepted = store.transition("quotation", "quote-1", "accepted", "someone-else")
    assert accepted["status"] == "accepted"
