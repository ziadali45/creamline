"""System operations: export/import manifest and refusals, backup and
restore verification, metrics, audit commands."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import ADMIN, Cli


def test_export_import_round_trip(cli_admin: Cli, tmp_path: Path) -> None:
    bundle_path = tmp_path / "bundle.json"
    exported = cli_admin.ok("system", "export", "--path", str(bundle_path), json_output=True).json()
    assert exported["format"] == "creamline-bundle/1"
    assert exported["counts"]["actor"] == 4
    assert exported["total_rows"] == 4
    assert len(exported["sha256"]) == 64
    bundle = json.loads(bundle_path.read_text())
    actor_rows = bundle["entities"]["actor"]
    assert all("credential_hash" not in row for row in actor_rows)

    fresh = Cli(tmp_path / "fresh.db")
    fresh.add_actor("root", "admin")
    imported = fresh.ok(
        "system",
        "import",
        "--path",
        str(bundle_path),
        actor="root",
        json_output=True,
    ).json()
    assert imported["partial"] is False
    assert imported["imported"]["actor"] == 4
    listed = fresh.ok("access", "actor", "list", actor="root")
    assert ADMIN in listed.out


def test_import_refusals_are_reported_not_silent(cli_admin: Cli, tmp_path: Path) -> None:
    bundle_path = tmp_path / "bad.json"
    bundle = {
        "manifest": {"format": "creamline-bundle/1"},
        "entities": {
            "actor": [
                {"code": "ok1", "display_name": "Ok", "role": "viewer"},
                {"code": "bad1", "display_name": "Bad", "role": "superuser"},
                {"code": ADMIN, "display_name": "Dupe", "role": "admin"},
                {"code": "st1", "display_name": "State", "role": "viewer", "status": "archived"},
            ],
        },
    }
    bundle_path.write_text(json.dumps(bundle))
    result = cli_admin.run("system", "import", "--path", str(bundle_path), json_output=True)
    assert result.code == 1  # partial import is a negative answer
    report = result.json()
    assert report["partial"] is True
    assert report["imported"]["actor"] == 1
    codes = {refusal["code"] for refusal in report["refused"]}
    assert "duplicate_code" in codes
    assert "status_import_not_allowed" in codes
    assert "schema_invalid" in codes  # role outside the choice set
    unknown_path = tmp_path / "unknown.json"
    unknown_path.write_text(
        json.dumps(
            {
                "manifest": {"format": "creamline-bundle/1"},
                "entities": {"nope_entity": [{"code": "x"}]},
            }
        )
    )
    unknown = cli_admin.run("system", "import", "--path", str(unknown_path))
    assert unknown.code == 2 and "unknown_entity" in unknown.err


def test_import_status_opt_in(cli_admin: Cli, tmp_path: Path) -> None:
    bundle_path = tmp_path / "state.json"
    bundle_path.write_text(
        json.dumps(
            {
                "manifest": {"format": "creamline-bundle/1"},
                "entities": {
                    "actor": [
                        {
                            "code": "old",
                            "display_name": "Old",
                            "role": "viewer",
                            "status": "archived",
                        },
                    ]
                },
            }
        )
    )
    result = cli_admin.ok(
        "system",
        "import",
        "--path",
        str(bundle_path),
        "--allow-status-import",
        json_output=True,
    )
    assert result.json()["imported"]["actor"] == 1
    shown = cli_admin.ok("access", "actor", "show", "old")
    assert "status: archived" in shown.out


def test_backup_restore_and_checksum(cli_admin: Cli, tmp_path: Path) -> None:
    backup_path = tmp_path / "backup.db"
    manifest = cli_admin.ok("system", "backup", "--path", str(backup_path), json_output=True).json()
    assert manifest["encrypted"] is False
    assert manifest["bytes"] > 0
    assert len(manifest["sha256"]) == 64

    wrong = cli_admin.run(
        "system",
        "restore",
        "--path",
        str(backup_path),
        "--sha256",
        "0" * 64,
    )
    assert wrong.code == 2 and "backup_checksum" in wrong.err

    # Mutate, then restore back: the mutation must disappear.
    cli_admin.ok(
        "access",
        "actor",
        "add",
        "--code",
        "temp",
        "--display-name",
        "Temp",
        "--role",
        "viewer",
    )
    restored = cli_admin.ok(
        "system",
        "restore",
        "--path",
        str(backup_path),
        "--sha256",
        manifest["sha256"],
        json_output=True,
    ).json()
    assert restored["restored_from"] == str(backup_path)
    gone = cli_admin.run("access", "actor", "show", "temp")
    assert gone.code == 1


def test_encrypted_backup(cli_admin: Cli, tmp_path: Path) -> None:
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode()
    backup_path = tmp_path / "secret.db"
    manifest = cli_admin.ok(
        "system",
        "backup",
        "--path",
        str(backup_path),
        json_output=True,
        env={"CREAMLINE_BACKUP_KEY": key},
    ).json()
    assert manifest["encrypted"] is True
    assert manifest["path"].endswith(".enc")
    raw = Path(manifest["path"]).read_bytes()
    assert not raw.startswith(b"SQLite format 3")
    restored = cli_admin.ok(
        "system",
        "restore",
        "--path",
        manifest["path"],
        env={"CREAMLINE_BACKUP_KEY": key},
    )
    assert "restored_from:" in restored.out
    no_key = cli_admin.run("system", "restore", "--path", manifest["path"])
    assert no_key.code == 2


def test_metrics_and_audit_commands(cli_admin: Cli) -> None:
    metrics = cli_admin.ok("system", "metrics")
    assert "creamline_commands_total" in metrics.out
    assert 'entity="actor"' in metrics.out
    audit = cli_admin.ok("system", "audit", "--limit", "3", json_output=True).json()
    assert audit["shown"] == 3 and audit["total"] >= 4
    verify = cli_admin.ok("system", "audit-verify", json_output=True).json()
    assert verify["ok"] is True
    bad_limit = cli_admin.run("system", "audit", "--limit", "0")
    assert bad_limit.code == 2
    commands = cli_admin.ok("system", "commands", json_output=True).json()
    assert commands["entities"] >= 2
    assert commands["leaf_commands"] > commands["entities"] * 7
