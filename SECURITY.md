# Security

## Attribution is not authentication (default posture)

Creamline is built first for a single-operator machine. In the
default posture the `--actor` name is **attribution**: it is
recorded in the audit log for every mutation, and an unregistered
name acts as the local owner. That keeps the audit trail meaningful
without ceremony, but it does not prove who ran a command. Anyone
with shell access to the machine and the database file can act as
any actor. The database and backups are created `0600` (including
WAL sidecars), which is the boundary in this posture.

## Shared-host posture (opt-in)

Three independent switches harden a shared host; run
`creamline access posture` to see which gaps remain open and
`creamline access setup-checklist` for the ordered steps:

- `CREAMLINE_STRICT_ACTORS=1` — only registered, active actors may
  act; unknown names are refused.
- `CREAMLINE_REQUIRE_CREDENTIAL=1` — mutations require the actor's
  password (`CREAMLINE_ACTOR_PASSWORD`) verified against a salted
  PBKDF2 hash. Actors without a credential set are refused, reads
  stay open, and repeated failures are counted on the actor record.
- `CREAMLINE_CREDENTIAL_POLICY=strict` — new passwords need at
  least 12 characters across lower, upper, digit, and symbol
  classes. Candidates are never echoed in errors or logs.
- Scoped API tokens (`creamline access issue-token`) gate dispatch
  for integrations: the secret is shown once, only its SHA-256
  digest is stored in a secret field excluded from display and
  export, and verification enforces status, expiry, category scope,
  use allowance, owner binding, and the owner's role. Presenting a
  token always verifies it, in every posture.

Roles (`admin`, `manager`, `maker`, `qa`, `viewer`) map to command
categories (`read`, `write`, `admin`). Export, import, backup,
restore, and actor/token management are admin commands. Approval
lifecycle states enforce segregation of duties: the creating actor
cannot approve their own record.

## Data protection

- Secrets come from the environment only (`CREAMLINE_ACTOR_PASSWORD`,
  `CREAMLINE_API_TOKEN`, `CREAMLINE_BACKUP_KEY`, `SENTRY_DSN`) and
  are never written to the database, exports, or logs. The
  `--api-token` flag exists for convenience; prefer the
  environment variable, since argv shows in process listings.
- Whole-district export is an admin command and returns a manifest
  with per-entity counts and a SHA-256 of the canonical bundle.
  Secret fields are excluded from export and CSV.
- Import validates rows against a JSON Schema derived from the
  declarations, applies in dependency order in one transaction
  with a savepoint per row, and refuses non-initial lifecycle
  states unless explicitly allowed — importing an approved record
  would bypass transition and segregation checks.
- Backup uses SQLite's online backup API, writes `0600`, and can
  encrypt with a Fernet key from `CREAMLINE_BACKUP_KEY`. Restore
  verifies checksum and integrity before replacing anything. It
  authorises against filesystem access because it replaces the very
  database whose actors would authorise it; the CLI gates it as an
  admin command and the file permissions are the real boundary.
- SQL values are always bound parameters; identifiers reach SQL
  only through a closed allowlist derived from declarations; LIKE
  wildcards in search text are escaped.
- The audit log is hash-chained: each entry hashes the previous
  entry's hash with its own fields, in the mutation transaction.
  `creamline system audit-verify` names the first break; legacy
  unhashed rows are counted, never silently re-hashed. The chain
  is unkeyed, so it detects edits that do not recompute the
  chain; someone with write access to the database file could
  recompute it end to end. Anchor the head hash outside the file
  (for example in backup manifests) where that threat matters.

## Error tracking and logging

Structured logs go to stderr (JSON with `CREAMLINE_LOG=json`) and
carry group, command, outcome, and timing — never record contents.
Sentry initialises only when `SENTRY_DSN` is set; captured errors
carry group/command/error-code tags and no default PII.

## Reporting

Report suspected vulnerabilities privately to the maintainer with
a reproduction. Do not include real credentials, tokens, or
database files in reports.
