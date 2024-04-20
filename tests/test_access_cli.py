"""Access posture through the real CLI: bootstrap, strict, credential,
scoped tokens, role categories, and secret masking."""

from __future__ import annotations

import json

from conftest import ADMIN, MAKER, VIEWER, Cli


def test_bootstrap_then_attribution(cli: Cli) -> None:
    health = cli.ok("system", "health", actor=None)
    assert "ok: True" in health.out
    cli.add_actor(ADMIN, "admin")
    # Default posture: unregistered name is local owner (attribution).
    result = cli.ok("access", "summary", actor="stranger")
    assert "active_admins: 1" in result.out


def test_strict_actors_refuse_unknown(cli_admin: Cli) -> None:
    result = cli_admin.run(
        "access",
        "summary",
        actor="stranger",
        env={"CREAMLINE_STRICT_ACTORS": "1"},
    )
    assert result.code == 1
    assert "unknown_actor" in result.err
    ok = cli_admin.run("access", "summary", actor=ADMIN, env={"CREAMLINE_STRICT_ACTORS": "1"})
    assert ok.code == 0


def test_viewer_cannot_write_or_admin(cli_admin: Cli) -> None:
    write = cli_admin.run(
        "access",
        "actor",
        "add",
        "--code",
        "new",
        "--display-name",
        "New",
        "--role",
        "viewer",
        actor=VIEWER,
    )
    assert write.code == 1 and "permission_denied" in write.err
    admin = cli_admin.run("access", "posture", actor=VIEWER)
    assert admin.code == 0  # posture is a read command
    export = cli_admin.run("system", "export", "--path", "x.json", actor=MAKER)
    assert export.code == 1 and "permission_denied" in export.err
    read = cli_admin.ok("access", "actor", "list", actor=VIEWER)
    assert ADMIN in read.out


def test_credential_mode(cli_admin: Cli) -> None:
    weak = cli_admin.run(
        "access",
        "set-credential",
        ADMIN,
        env={"CREAMLINE_NEW_PASSWORD": "short"},
    )
    assert weak.code == 2 and "weak_password" in weak.err
    assert "short" not in weak.err.split("weak_password")[-1]
    missing = cli_admin.run("access", "set-credential", ADMIN, env={})
    assert missing.code == 2 and "credential_missing" in missing.err
    cli_admin.ok(
        "access",
        "set-credential",
        ADMIN,
        env={"CREAMLINE_NEW_PASSWORD": "correct horse battery"},
    )
    shown = cli_admin.ok("access", "actor", "show", ADMIN)
    assert "pbkdf2" not in shown.out  # secret field never displayed
    env = {"CREAMLINE_REQUIRE_CREDENTIAL": "1"}
    refused = cli_admin.run("access", "summary", actor=ADMIN, env=env)
    assert refused.code == 1 and "credential_required" in refused.err
    wrong = cli_admin.run(
        "access",
        "summary",
        actor=ADMIN,
        env={**env, "CREAMLINE_ACTOR_PASSWORD": "wrong password here"},
    )
    assert wrong.code == 1 and "credential_invalid" in wrong.err
    ok = cli_admin.run(
        "access",
        "summary",
        actor=ADMIN,
        env={**env, "CREAMLINE_ACTOR_PASSWORD": "correct horse battery"},
    )
    assert ok.code == 0
    # Maker has no credential: refused with the named gap.
    maker = cli_admin.run("access", "summary", actor=MAKER, env=env)
    assert maker.code == 1 and "credential_not_set" in maker.err


def test_scoped_token_gates_dispatch(cli_admin: Cli) -> None:
    issued = cli_admin.ok(
        "access",
        "issue-token",
        "--code",
        "sync",
        "--owner",
        MAKER,
        "--scope",
        "read",
        "--expires-on",
        "2027-01-01",
        "--allowance",
        "2",
        json_output=True,
    )
    presented = json.loads(issued.out)["presented"]
    assert presented.startswith("cl_sync_")
    env = {"CREAMLINE_API_TOKEN": presented}
    read = cli_admin.run("access", "summary", actor=None, env=env)
    assert read.code == 0
    write = cli_admin.run(
        "access",
        "actor",
        "add",
        "--code",
        "nope",
        "--display-name",
        "Nope",
        "--role",
        "viewer",
        actor=None,
        env=env,
    )
    assert write.code == 1 and "permission_denied" in write.err
    # Allowance is 2: the read consumed one, the category-refused
    # write consumed none, so one more read fits and the next refuses.
    second = cli_admin.run("access", "summary", actor=None, env=env)
    assert second.code == 0
    third = cli_admin.run("access", "summary", actor=None, env=env)
    assert third.code == 1 and "token_allowance" in third.err
    bogus = cli_admin.run(
        "access",
        "summary",
        actor=None,
        env={"CREAMLINE_API_TOKEN": "cl_sync_wrongsecret"},
    )
    assert bogus.code == 1 and "token_invalid" in bogus.err


def test_token_revoke_and_expiry(cli_admin: Cli) -> None:
    issued = cli_admin.ok(
        "access",
        "issue-token",
        "--code",
        "old",
        "--owner",
        ADMIN,
        "--scope",
        "read",
        "--expires-on",
        "2020-01-01",
        json_output=True,
    )
    presented = json.loads(issued.out)["presented"]
    expired = cli_admin.run("access", "summary", actor=None, env={"CREAMLINE_API_TOKEN": presented})
    assert expired.code == 1 and "token_expired" in expired.err
    issued2 = cli_admin.ok(
        "access",
        "issue-token",
        "--code",
        "live",
        "--owner",
        ADMIN,
        "--scope",
        "read",
        "--purpose",
        "reporting",
        json_output=True,
    )
    presented2 = json.loads(issued2.out)["presented"]
    cli_admin.ok("access", "revoke-token", "live")
    revoked = cli_admin.run(
        "access", "summary", actor=None, env={"CREAMLINE_API_TOKEN": presented2}
    )
    assert revoked.code == 1 and "token_inactive" in revoked.err


def test_posture_and_checklist(cli_admin: Cli) -> None:
    posture = cli_admin.ok("access", "posture", json_output=True).json()
    assert posture["active_admins"] == 1
    assert posture["ready_for_shared_host"] is False
    assert any("strict actors off" in gap for gap in posture["gaps"])
    checklist = cli_admin.ok("access", "setup-checklist", json_output=True).json()
    assert checklist["total"] == 6
    assert checklist["done"] >= 1


def test_cli_contracts(cli_admin: Cli) -> None:
    unknown_group = cli_admin.run("nope", "summary")
    assert unknown_group.code == 2
    unknown_command = cli_admin.run("access", "nope")
    assert unknown_command.code == 2
    help_result = cli_admin.run("--help", actor=None)
    assert help_result.code == 0 and "access" in help_result.out
    group_help = cli_admin.run("access", "--help")
    assert group_help.code == 0 and "issue-token" in group_help.out
    version = cli_admin.run("--version", actor=None)
    assert version.code == 0 and "creamline" in version.out
    json_error = cli_admin.run("access", "actor", "show", "ghost", json_output=True)
    assert json_error.code == 1
    assert json.loads(json_error.out)["error"] == "not_found"
    bad_flag = cli_admin.run("access", "actor", "add", "--code", "x")
    assert bad_flag.code == 2
