# Contributing

## Setup

```bash
make setup
make gate
```

`make setup` syncs the locked dependency set (`uv.lock`, dev
extra included) into `.venv`. Without uv, create `.venv` yourself
and install the pinned export into it: `pip install -r
requirements-dev.txt` plus `pip install -e . --no-deps`; the
Makefile targets call `.venv/bin/...` either way. When
dependencies change, run `uv lock`, re-export `requirements.txt`
and `requirements-dev.txt` from the lock (commands in their
headers), and commit all three together; CI runs
`uv lock --check` on a stale lock, and
`test_requirements_exports_match_lock` fails when an export
drifts from the lock.

`make gate` runs lint, format check, the EditorConfig checker,
mypy strict, the duplication gate, pip-audit, and the full pytest
suite with the coverage floor. All of it must pass before a change
is proposed; check exit codes directly, never through a pipe.

## How changes land

- One real, self-contained change per commit at a genuine seam:
  a spec plus its migration, validators, domain rules, CLI rows
  plus docs, domain tests, CLI tests. The tree stays green at
  every commit.
- Conventional-commit prefixes (`feat:`, `fix:`, `refactor:`,
  `test:`, `docs:`, `build:`, `ci:`, `chore:`) where natural.
- When refactoring, delete the replaced code in the same commit.
  Superseded paths, wrappers, and dead code do not linger.
- New entities are declarations in `specs_<area>.py` plus a new
  frozen migration module; never edit a landed migration.
  Cross-entity rules register as hooks from `domain_<area>.py`.
  Special commands are table rows in `commands_<area>.py`.
- Tests assert outcomes — exact values, error codes, exit codes —
  through the domain and the real CLI entry point. Seed through
  domain creators where feasible. Regenerate `docs/commands.md`
  with `make docs` when the surface changes; a test pins it.
- Duplication ceilings in the Makefile and CI ratchet down only.
  When the gate goes red, deduplicate; never raise a ceiling.
- The coverage floor sits at the measured level and rises as
  tests land. Update every place it is stated (Makefile, CI,
  this file) in the same change.

Current quality numbers: coverage floor 95, duplication ceilings
16.0% filtered / 2 repeated blocks. These move only in the
improving direction, with the measurement in the commit message
or pull request description.

## Style

- Exact integer arithmetic: cents, millilitres, grams,
  milli-degrees, basis points. No floats for money or quantities.
- Typed errors with stable codes; invalid input fails loudly.
  Nothing is silently clamped, zeroed, or corrected.
- Comments explain decisions and invariants, never restate code.
- Modules cap around 300 lines; split at real seams. Frozen
  migration modules are exempt because their DDL is history.
- SQL values are bound parameters; identifiers only through the
  declaration allowlist. No queries inside row loops.
