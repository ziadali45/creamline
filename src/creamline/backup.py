"""Checked backup and restore.

Backup uses SQLite's online backup API so a live database copies
consistently, writes ``0600``, and records a SHA-256 sidecar in the
returned manifest. With ``CREAMLINE_BACKUP_KEY`` set (a Fernet key
from the environment, never a file in the repo) the copy is
encrypted. Restore verifies the checksum before replacing anything
and authorises against filesystem access: it replaces the very
database whose actors would authorise it, so the CLI gates it as
an admin command and SECURITY.md states the reasoning.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING

from creamline.errors import EnvironmentError_, ValidationError
from creamline.store_api import Store

if TYPE_CHECKING:
    from cryptography.fernet import Fernet


_ENCRYPTED_SUFFIX = ".enc"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fernet() -> Fernet | None:
    key = os.environ.get("CREAMLINE_BACKUP_KEY", "").strip()
    if not key:
        return None
    from cryptography.fernet import Fernet

    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise EnvironmentError_(
            "bad_backup_key", "CREAMLINE_BACKUP_KEY is not a valid Fernet key"
        ) from exc


def create_backup(store: Store, destination: str | Path) -> dict[str, object]:
    """Copy the database to ``destination`` and return its manifest."""
    target = Path(destination)
    if str(store.path) == ":memory:":
        raise EnvironmentError_("backup_memory", "an in-memory database cannot be backed up")
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_suffix(target.suffix + ".staging")
    dest_conn = sqlite3.connect(str(staging))
    try:
        store.conn.backup(dest_conn)
    finally:
        dest_conn.close()
    data = staging.read_bytes()
    staging.unlink()
    fernet = _fernet()
    encrypted = fernet is not None
    if fernet is not None:
        data = fernet.encrypt(data)
        if not str(target).endswith(_ENCRYPTED_SUFFIX):
            target = Path(str(target) + _ENCRYPTED_SUFFIX)
    target.write_bytes(data)
    os.chmod(target, 0o600)
    return {
        "path": str(target),
        "bytes": len(data),
        "sha256": _sha256(data),
        "encrypted": encrypted,
        "schema_version": store.schema_version,
    }


def restore_backup(
    store: Store, source: str | Path, expected_sha256: str = ""
) -> dict[str, object]:
    """Replace the database contents from a verified backup file."""
    path = Path(source)
    if not path.exists():
        raise EnvironmentError_("backup_missing", f"backup file {path} does not exist")
    data = path.read_bytes()
    digest = _sha256(data)
    if expected_sha256 and digest != expected_sha256:
        raise ValidationError(
            "backup_checksum",
            f"backup checksum {digest} does not match expected {expected_sha256}; "
            "refusing to restore",
        )
    if str(path).endswith(_ENCRYPTED_SUFFIX):
        fernet = _fernet()
        if fernet is None:
            raise EnvironmentError_(
                "backup_key_missing",
                "backup is encrypted but CREAMLINE_BACKUP_KEY is not set",
            )
        from cryptography.fernet import InvalidToken

        try:
            data = fernet.decrypt(data)
        except InvalidToken as exc:
            raise ValidationError(
                "backup_decrypt", "backup could not be decrypted with the configured key"
            ) from exc
    if not data.startswith(b"SQLite format 3\x00"):
        raise ValidationError("backup_format", "backup is not a SQLite database file")
    staging = store.path.with_suffix(store.path.suffix + ".restore-staging")
    staging.write_bytes(data)
    os.chmod(staging, 0o600)
    source_conn = sqlite3.connect(str(staging))
    try:
        integrity = source_conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise ValidationError("backup_integrity", f"backup integrity check failed: {integrity}")
        source_conn.backup(store.conn)
    finally:
        source_conn.close()
        staging.unlink(missing_ok=True)
    return {"restored_from": str(path), "sha256": digest, "bytes": len(data)}
