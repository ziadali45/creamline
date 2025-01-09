# Architecture

Creamline is layered so each kind of knowledge has one home:

```
declarations (specs_*.py)   entity shape: fields, kinds, refs, states
        |
validation                  value checks, batched reference resolution
        |
store (SQLite)              transactions, audit chain, migrations
        |
domain (domain_*.py)        cross-entity rules, figures, operations
        |
commands (commands_*.py)    special-command table rows, thin handlers
        |
cli                         lazy per-group parsers, dispatch, rendering
```

## Declarations

Each operational area declares its entities as data in a
`specs_<area>.py` module: fields with kinds (`cents`, `ml`,
`grams`, `bp`, `mdeg`, `count`, `date`, `bool`, `choice`, `ref`,
`text`, `int`), required flags, ranges, choices, references,
secret flags, lifecycle states, and allowed transitions. The
registry refuses duplicate entities, groups, tables, fields, and
reserved field names at import time. Table names derive from one
pluralisation rule shared by DDL and summaries, with an explicit
override where the naive plural would be wrong.

Generic entity commands, validation, DDL derivation, import
schemas, CSV export, and the generated command reference all read
these declarations. Adding a field is one declaration line plus a
migration; nothing else needs to know.

## Store and migrations

SQLite in WAL mode with foreign keys and a busy timeout. Writes run
under `BEGIN IMMEDIATE`; nested transaction calls join the outer
boundary, so a multi-row operation commits or rolls back as one.
Domain hooks run inside the write transaction, so check-then-write
rules cannot race another writer.

Migrations are append-only modules of frozen literal DDL, applied
in contiguous version order, each in its own transaction, with a
SHA-256 checksum recorded at apply time and verified on every
open. Editing landed migration text refuses to open the database
and names the version. `schema.ddl_for` is the derivation used to
author those literals; the literals are what runs.

Reads are bounded and batched: filtered listing with validated
paging, exhaustive-or-refuse scans past a 250,000-row bound,
grouped counts and sums in SQL for single-table aggregates, and
chunked whole-registry counts under SQLite's compound-SELECT cap.
Cross-entity reports take one bounded scan per entity they join
and aggregate in Python; no report queries per row — lines,
readings, trials, and lots are grouped from a single read.
Reference checks batch by target table with one `json_each`
query. The one deliberate raw-SQL read is the safety trace BFS:
frontier membership across both link directions is a bound
`json_each` query per level, which the filter surface cannot
express, and the code says so where it lives.

## Domain rules

`domain_<area>.py` modules register validation and transition
hooks and expose figure/operation functions returning plain data.
Rules refuse with typed errors and stable codes; nothing is
silently clamped, zeroed, or corrected. Arithmetic is integer-only
(cents, millilitres, grams, milli-degrees, basis points) with
half-up ratio rounding and exact largest-remainder splits where a
total must divide without loss.

## CLI

The dispatcher builds only the requested group's parser. Generic
entity actions come from declarations; special commands are table
rows (group, name, category, summary, argument spec, handler) in
`commands_<area>.py`. Handlers parse, call domain, and return data;
rendering formats only, so text and JSON cannot disagree. Exit
codes are contractual: 0 answered, 1 negative or partial answer,
2 unusable input or environment.

## Access, audit, interchange

Actor resolution, roles and categories, PBKDF2 credentials, scoped
API tokens, and the posture report live in `access.py` and
`posture.py`; the contract is documented in `SECURITY.md`. Every
mutation appends a hash-chained audit entry in the same
transaction. Bundle export carries a manifest with counts and a
SHA-256; import validates rows against declaration-derived JSON
Schema, applies in reference-dependency order (cycles refused by
name) with a savepoint per row, and refuses non-initial states
unless explicitly allowed. Backup and restore are checked and
optionally Fernet-encrypted; see `docs/operations.md`.

## Observability

structlog emits one line per command outcome to stderr (JSON with
`CREAMLINE_LOG=json`). Prometheus counters and a histogram increment
in the dispatcher; `system metrics` renders the registry after
refreshing per-entity record gauges from chunked counts. Sentry
initialises only from `SENTRY_DSN` in the environment and captures
unhandled errors with group/command/code tags and no record data.

## Quality gates

Ruff lint and format, an EditorConfig checker over the tracked
tree, mypy strict, a self-written duplication gate with ceilings
that ratchet down only, pip-audit, and pytest with a coverage
floor at the measured level. Modules cap around 300 lines and
split at real seams; frozen migration modules are exempt from the
cap and from duplication measurement because their DDL is history.
