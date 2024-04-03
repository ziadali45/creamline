# Operations

## Running

Creamline is a single CLI over a single SQLite file. Point
`--db` (or `CREAMLINE_DB`) at the database; it is created, migrated,
and chmodded `0600` (with WAL sidecars) on first use. There is no
server to run. For shared use, run commands over SSH or from a
service account and enable the shared-host posture in
`SECURITY.md`: strict actors, credential-required mode, strict
credential policy, and scoped tokens for integrations.
`creamline access posture` names the remaining gaps;
`creamline access setup-checklist` orders the steps.

## Health and metrics

- `creamline system health` — integrity check, schema version,
  entity and record counts. Exit 1 when integrity is not `ok`.
  The container healthcheck runs exactly this.
- `creamline system metrics` — Prometheus exposition format after
  refreshing per-entity record gauges. Scrape it from cron or a
  node exporter textfile collector; counters are per-process, so
  treat command counters as invocation samples and record gauges
  as the durable signal.
- Logs go to stderr, one structured line per command outcome.
  Set `CREAMLINE_LOG=json` for log aggregation. Set `SENTRY_DSN`
  to capture unhandled errors with group/command/code tags.

## Backup and restore

```bash
creamline --db creamline.db --actor ada system backup --path backups/creamline-2026-06-01.db
creamline --db creamline.db --actor ada system restore --path backups/creamline-2026-06-01.db --sha256 <digest>
```

Backup uses SQLite's online backup API (consistent while the
database is live), writes `0600`, and prints a manifest with byte
count, SHA-256, encryption state, and schema version. Set
`CREAMLINE_BACKUP_KEY` to a Fernet key to encrypt; the file gains
an `.enc` suffix. Restore verifies the expected checksum when
given, decrypts when needed, checks the SQLite header and
integrity, and only then replaces the database contents. Restore
is an admin command authorised by filesystem access — protect the
backup directory like the database itself. Test restores on a
scratch `--db` path before trusting a backup schedule.

## Export and import

`system export --path bundle.json` writes the whole district as
JSON with a manifest (counts, total rows, schema version, SHA-256
of the canonical entities object). Secret fields never export.
`system import --path bundle.json` validates every row against a
declaration-derived JSON Schema, applies in dependency order in
one transaction with a savepoint per row, and reports refused rows
by entity, index, and stable code; a partial import exits 1.
Non-initial lifecycle states are refused unless
`--allow-status-import` is passed, because they bypass transition
and segregation checks. Per-entity CSV is available as
`creamline <group> <entity> export-csv PATH`.

## Upgrades

Migrations apply automatically on open, in version order, each
atomically, with checksums verified for already-applied versions.
A checksum refusal means landed migration text changed; restore
the frozen text rather than editing the database by hand. Take a
backup before upgrading, then run `system health` and
`system audit-verify` after.

## Audit

Every mutation records actor, action, entity, record code, and
detail in a hash-chained log inside the mutation transaction.
`creamline system audit --limit 100` pages entries (limit and
offset validated); `creamline system audit-verify` recomputes the
chain and exits 1 naming the first break. Legacy unhashed rows are
counted in the report, never silently re-hashed.

## Troubleshooting

- `unknown_actor` in strict mode: register the actor first
  (`access actor add`) or check `CREAMLINE_ACTOR`.
- `credential_not_set`: set a password with
  `access set-credential` before enabling credential-required mode.
- `migration_checksum`: landed migration text changed; see Upgrades.
- `scan_bound`: a report matched more than 250,000 rows; narrow
  filters instead of expecting a partial answer.
- `database_unusable`: check the `--db` path, directory
  permissions, and that the file is a SQLite database.
