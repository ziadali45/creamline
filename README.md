# Creamline

Creamline is a production-quality command-line tool for dairy
creamery and cheese production operations: milk suppliers and
contracts, intake quality testing, silos and pasteurisation,
cultures and cheese vats, moulding, pressing and brining, aging
caves and affinage, grading and yield accounting, packaging and
labelling, wholesale and shop sales, food safety and traceability,
cleaning-in-place, maintenance, and finance basics.

It is one Python package over one SQLite database. Every record
type is declared once; generic commands, validation, import/export,
and the command reference all derive from those declarations.
Domain rules — intake acceptance, silo capacity, pasteurisation
compliance, vat yield, brine strength, affinage schedules, grading
bands, FEFO stock allocation, lab limits, recall scope — live in
domain modules and refuse invalid operations with typed errors and
stable codes instead of silently correcting them.

## Install

Requires Python 3.10 or newer.

```bash
pip install -e .
```

Dependencies are locked in `uv.lock`; `requirements.txt` and
`requirements-dev.txt` are exports of that lock for pip-based
installs and the production image. Without uv, the pip equivalent
is `pip install -r requirements.txt` plus `pip install -e . --no-deps`
in a virtual environment.

Or with Docker:

```bash
docker build -t creamline:local .
docker run --rm -v creamline-data:/data creamline:local system health
```

## Quick start

Global flags precede the group: `--db PATH`, `--actor NAME`,
`--json`, `--api-token TOKEN`. Prefer the `CREAMLINE_API_TOKEN`
environment variable over the flag: argv is visible in process
listings on a shared host. The database is created and migrated
on first use.

```bash
creamline --db demo.db system health
creamline --db demo.db access actor add --code ada --display-name "Ada Maker" --role admin
creamline --db demo.db --actor ada suppliers supplier add --code hill-farm --name "Hill Farm" --region north
creamline --db demo.db --actor ada suppliers contract add --code hill-2026 --supplier hill-farm --starts-on 2026-01-01 --ends-on 2026-12-31 --base-price-cents-per-litre 42
creamline --db demo.db --actor ada intake milk-intake add --code load-001 --supplier hill-farm --received-on 2026-06-01 --volume-ml 4200000 --temperature-mdeg 4200 --fat-bp 390 --protein-bp 330
creamline --db demo.db --actor ada intake summary
creamline --db demo.db --actor ada --json system export --path bundle.json
```

Every entity supports `add`, `list`, `show`, `update`,
`transition`, `count`, and `export-csv`, for example
`creamline storage silo list --status active`. Special commands
per group (summaries, acceptances, fulfilment, verification) are
listed by `creamline <group> --help` and in
[docs/commands.md](docs/commands.md), which is generated from the
declarations and pinned by tests.

## Concepts

- **Exact integers only.** Money is USD cents, milk is millilitres,
  cheese is grams, temperature is milli-degrees Celsius, ratios are
  basis points. Fractional cents and float quantities are refused.
- **Lifecycle states.** Records move through declared transitions;
  approval states need a second actor (segregation of duties).
  Status never changes through `update` or plain import.
- **Audit.** Every mutation appends a hash-chained audit entry in
  the same transaction. `creamline system audit-verify` recomputes
  the chain and names the first break.
- **Attribution vs authentication.** By default actor names are
  attribution on a single-operator machine. Strict actors,
  credential-required mode, and scoped API tokens are opt-in for
  shared hosts; see [SECURITY.md](SECURITY.md) and
  `creamline access posture`.
- **Exhaustive or refuse.** Listings and reports page internally
  and refuse past a scan bound rather than returning partial data
  dressed as complete.
- **Exit codes.** 0 answered, 1 negative or partial answer,
  2 unusable input or environment, consistently across handlers.

## Configuration

Environment variables (see `.env.example`): `CREAMLINE_DB`,
`CREAMLINE_ACTOR`, `CREAMLINE_STRICT_ACTORS`,
`CREAMLINE_REQUIRE_CREDENTIAL`, `CREAMLINE_ACTOR_PASSWORD`,
`CREAMLINE_API_TOKEN`, `CREAMLINE_CREDENTIAL_POLICY`,
`CREAMLINE_LOG=json`, `CREAMLINE_BACKUP_KEY`, `SENTRY_DSN`.
Secrets come from the environment only and are never stored in
the database or exports; token and credential hashes are secret
fields excluded from display and export.

## Development

```bash
make setup   # pip install -e '.[dev]'
make gate    # lint, format, editorconfig, mypy strict, duplication,
             # pip-audit, full pytest with coverage floor
make docs    # regenerate docs/commands.md
```

Without uv, create a virtual environment named `.venv` and install
the pinned development set into it instead: `pip install -r
requirements-dev.txt` plus `pip install -e . --no-deps`. The
Makefile gate targets call `.venv/bin/...`, so they work unchanged
once that environment exists.

Architecture is described in [docs/architecture.md](docs/architecture.md),
operations in [docs/operations.md](docs/operations.md), and the
security contract in [SECURITY.md](SECURITY.md). Contributions
follow [CONTRIBUTING.md](CONTRIBUTING.md); changes are recorded in
[CHANGELOG.md](CHANGELOG.md).

## Licence

MIT. See [LICENSE](LICENSE).
