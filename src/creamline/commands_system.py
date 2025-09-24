"""System commands: health, metrics, audit, interchange, backup."""

from __future__ import annotations

import json
from pathlib import Path

from creamline import audit as audit_log
from creamline import backup as backup_ops
from creamline import interchange, observability
from creamline.commands import Arg, Context, admin_command, leaf_count, read_command
from creamline.commands_rows import area_commands
from creamline.completion import render_completion
from creamline.declarations import Value
from creamline.domain_audit_analytics import audit_activity_report
from creamline.errors import ValidationError
from creamline.store_queries import registry_counts


@read_command("system", "health", "database integrity, schema, and record counts")
def health(ctx: Context, args: dict[str, Value]) -> tuple[object, int]:
    return observability.run_healthcheck(ctx.store)


@read_command("system", "metrics", "Prometheus metrics exposition")
def metrics(ctx: Context, args: dict[str, Value]) -> str:
    observability.refresh_record_gauges(registry_counts(ctx.store.conn, ctx.store.registry))
    return observability.render_metrics()


@read_command(
    "system",
    "audit",
    "page the hash-chained audit log",
    args=(
        Arg("limit", "int", default=100, help="page size, 1-1000"),
        Arg("offset", "int", default=0, help="rows to skip"),
    ),
)
def audit_list(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    entries, total = audit_log.list_entries(
        ctx.store.conn,
        limit=int(args["limit"]) if args["limit"] is not None else 100,
        offset=int(args["offset"]) if args["offset"] is not None else 0,
    )
    return {"entries": entries, "total": total, "shown": len(entries)}


@read_command("system", "audit-verify", "recompute the audit hash chain")
def audit_verify(ctx: Context, args: dict[str, Value]) -> tuple[object, int]:
    report = audit_log.verify_chain(ctx.store.conn)
    return report, 0 if report["ok"] else 1


@admin_command(
    "system",
    "export",
    "export the whole district bundle with manifest",
    args=(Arg("path", required=True, help="destination JSON file"),),
)
def export(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    bundle = interchange.export_bundle(ctx.store)
    path = Path(str(args["path"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(bundle, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest = bundle["manifest"]
    if not isinstance(manifest, dict):
        raise ValidationError("bad_bundle", "export manifest is malformed")
    return {"path": str(path), **manifest}


@admin_command(
    "system",
    "import",
    "import a bundle with per-row refusals reported",
    args=(
        Arg("path", required=True, help="bundle JSON file"),
        Arg(
            "allow-status-import",
            "flag",
            help="accept non-initial lifecycle states (bypasses transition checks)",
        ),
    ),
)
def import_(ctx: Context, args: dict[str, Value]) -> tuple[object, int]:
    path = Path(str(args["path"]))
    if not path.exists():
        raise ValidationError("bundle_missing", f"bundle file {path} does not exist")
    try:
        bundle = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError("bad_bundle", f"bundle is not valid JSON: {exc}") from exc
    if not isinstance(bundle, dict):
        raise ValidationError("bad_bundle", "bundle root must be a JSON object")
    report = interchange.import_bundle(
        ctx.store, bundle, ctx.actor.name, allow_status_import=bool(args["allow-status-import"])
    )
    return report, 1 if report["partial"] else 0


@admin_command(
    "system",
    "backup",
    "checked backup, encrypted when a key is configured",
    args=(Arg("path", required=True, help="destination backup file"),),
)
def backup(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return backup_ops.create_backup(ctx.store, str(args["path"]))


@admin_command(
    "system",
    "restore",
    "restore from a verified backup file",
    args=(
        Arg("path", required=True, help="backup file"),
        Arg("sha256", help="expected SHA-256 of the backup file"),
    ),
)
def restore(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return backup_ops.restore_backup(
        ctx.store, str(args["path"]), expected_sha256=str(args["sha256"] or "")
    )


@read_command("system", "commands", "command surface summary by group")
def commands(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    registry = ctx.store.registry
    return {
        "groups": {
            group: {
                "summary": summary,
                "entities": [entity.name for entity in registry.in_group(group)],
            }
            for group, summary in sorted(registry.groups.items())
        },
        "entities": len(registry.entities),
        "leaf_commands": leaf_count(len(registry.entities)),
    }


@read_command(
    "system",
    "completion",
    "shell completion script generated from the command registry",
    args=(
        Arg(
            "shell",
            positional=True,
            required=True,
            choices=("bash", "zsh"),
            help="shell to generate completion for",
        ),
    ),
)
def completion(ctx: Context, args: dict[str, Value]) -> str:
    return render_completion(str(args["shell"]), ctx.store.registry)


area_commands("system").period(
    "audit-activity", "audit volume, actors, and security events", audit_activity_report
)
