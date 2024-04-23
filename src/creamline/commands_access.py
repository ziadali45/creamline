"""Access commands: credentials, tokens, posture, summary."""

from __future__ import annotations

import os

from creamline import access as access_ops
from creamline import credentials
from creamline import posture as posture_ops
from creamline.commands import Arg, Context, command
from creamline.declarations import Value
from creamline.domain_access import access_summary
from creamline.errors import ValidationError


@command(
    "access",
    "set-credential",
    "admin",
    "set an actor password from CREAMLINE_NEW_PASSWORD (never an argument)",
    args=(Arg("actor", positional=True, required=True, help="actor code"),),
)
def set_credential(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    candidate = os.environ.get("CREAMLINE_NEW_PASSWORD", "")
    if not candidate:
        raise ValidationError(
            "credential_missing",
            "set CREAMLINE_NEW_PASSWORD in the environment; passwords "
            "are never accepted as command arguments",
        )
    record = credentials.set_credential(
        ctx.store,
        str(args["actor"]),
        candidate,
        ctx.actor.name,
        policy=ctx.credential_policy,
    )
    return {"actor": record["code"], "credential_set_on": record["credential_set_on"]}


@command(
    "access",
    "issue-token",
    "admin",
    "issue a scoped api token; the secret is shown once",
    args=(
        Arg("code", required=True, help="token code, part of the presented secret"),
        Arg("owner", required=True, help="owning actor code"),
        Arg("scope", required=True, choices=("read", "write", "admin")),
        Arg("expires-on", help="expiry date YYYY-MM-DD"),
        Arg("allowance", "int", default=0, help="max uses; 0 means unlimited"),
        Arg("purpose", help="why this token exists"),
    ),
)
def issue_token(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    presented = access_ops.issue_token(
        ctx.store,
        str(args["code"]),
        str(args["owner"]),
        str(args["scope"]),
        ctx.actor.name,
        expires_on=str(args["expires-on"] or "") or None,
        allowance=int(args["allowance"] or 0),
        purpose=str(args["purpose"] or "") or None,
    )
    return {
        "token": args["code"],
        "presented": presented,
        "note": "shown once; only its digest is stored",
    }


@command(
    "access",
    "revoke-token",
    "admin",
    "revoke an api token immediately",
    args=(Arg("token", positional=True, required=True, help="token code"),),
)
def revoke_token(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.transition("api_token", str(args["token"]), "revoked", ctx.actor.name)
    return {"token": record["code"], "status": record["status"]}


@command("access", "posture", "read", "security posture report with named gaps")
def posture(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    report = posture_ops.posture(
        ctx.store,
        strict_actors=ctx.strict_actors,
        require_credential=ctx.require_credential,
        credential_policy=ctx.credential_policy,
    )
    return dict(report)


@command("access", "setup-checklist", "read", "ordered shared-host setup steps")
def setup_checklist(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    steps = posture_ops.setup_checklist(
        ctx.store,
        strict_actors=ctx.strict_actors,
        require_credential=ctx.require_credential,
        credential_policy=ctx.credential_policy,
    )
    return {"steps": steps, "done": sum(1 for step in steps if step["done"]), "total": len(steps)}


@command("access", "summary", "read", "actors, tokens, and credential coverage")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return access_summary(ctx.store.conn)
