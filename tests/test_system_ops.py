"""System operations: export/import manifest and refusals, backup and
restore verification, metrics, audit commands."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import ADMIN, Cli


def test_export_import_round_trip(cli_admin: Cli, tmp_path: Path) -> None:
    bundle_path = tmp_path / "bundle.json"
    exported = cli_admin.json("system", "export", path=str(bundle_path))
    assert exported["format"] == "creamline-bundle/1"
    assert exported["counts"]["actor"] == 4
    assert exported["total_rows"] == 4
    assert len(exported["sha256"]) == 64
    bundle = json.loads(bundle_path.read_text())
    actor_rows = bundle["entities"]["actor"]
    assert all("credential_hash" not in row for row in actor_rows)

    fresh = Cli(tmp_path / "fresh.db")
    fresh.add_actor("root", "admin")
    imported = fresh.json("system", "import", "--path", str(bundle_path), actor="root")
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
        "system", "import", "--path", str(bundle_path), "--allow-status-import", json_output=True
    )
    assert result.json()["imported"]["actor"] == 1
    shown = cli_admin.ok("access", "actor", "show", "old")
    assert "status: archived" in shown.out


def test_backup_restore_and_checksum(cli_admin: Cli, tmp_path: Path) -> None:
    system_cli = cli_admin.group("system")
    backup_path = tmp_path / "backup.db"
    manifest = system_cli.json("backup", path=str(backup_path))
    assert manifest["encrypted"] is False
    assert manifest["bytes"] > 0
    assert len(manifest["sha256"]) == 64

    wrong = system_cli.run("restore", "--path", str(backup_path), "--sha256", "0" * 64)
    assert wrong.code == 2 and "backup_checksum" in wrong.err

    # Mutate, then restore back: the mutation must disappear.
    cli_admin.add("access", "actor", "temp", display_name="Temp", role="viewer", actor=ADMIN)
    restored = system_cli.json("restore", path=str(backup_path), sha256=manifest["sha256"])
    assert restored["restored_from"] == str(backup_path)
    gone = cli_admin.run("access", "actor", "show", "temp")
    assert gone.code == 1


def test_encrypted_backup(cli_admin: Cli, tmp_path: Path) -> None:
    system_cli = cli_admin.group("system")
    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode()
    backup_path = tmp_path / "secret.db"
    manifest = system_cli.json(
        "backup", "--path", str(backup_path), env={"CREAMLINE_BACKUP_KEY": key}
    )
    assert manifest["encrypted"] is True
    assert manifest["path"].endswith(".enc")
    raw = Path(manifest["path"]).read_bytes()
    assert not raw.startswith(b"SQLite format 3")
    restored = system_cli.command(
        "restore", path=manifest["path"], env={"CREAMLINE_BACKUP_KEY": key}
    )
    assert "restored_from:" in restored.out
    no_key = system_cli.run("restore", "--path", manifest["path"])
    assert no_key.code == 2


def test_metrics_and_audit_commands(cli_admin: Cli) -> None:
    system_cli = cli_admin.group("system")
    metrics = system_cli.ok("metrics")
    assert "creamline_commands_total" in metrics.out
    assert 'entity="actor"' in metrics.out
    audit = system_cli.json("audit", limit="3")
    assert audit["shown"] == 3 and audit["total"] >= 4
    verify = system_cli.json("audit-verify")
    assert verify["ok"] is True
    bad_limit = system_cli.run("audit", "--limit", "0")
    assert bad_limit.code == 2
    commands = system_cli.json("commands")
    assert commands["entities"] >= 2
    assert commands["leaf_commands"] > commands["entities"] * 7


def test_import_unknown_row_keys_refused_not_dropped(cli_admin: Cli, tmp_path: Path) -> None:
    bundle_path = tmp_path / "unknown-key.json"
    bundle_path.write_text(
        json.dumps(
            {
                "manifest": {"format": "creamline-bundle/1"},
                "entities": {
                    "actor": [
                        {
                            "code": "typo",
                            "display_name": "Typo",
                            "role": "viewer",
                            "nickname": "not a declared field",
                        },
                        {"code": "fine", "display_name": "Fine", "role": "viewer"},
                    ]
                },
            }
        )
    )
    result = cli_admin.run("system", "import", "--path", str(bundle_path), json_output=True)
    assert result.code == 1
    report = result.json()
    assert report["imported"]["actor"] == 1
    assert [refusal["code"] for refusal in report["refused"]] == ["schema_invalid"]
    assert "nickname" in report["refused"][0]["message"]
