# Changelog

All notable changes to Creamline are recorded here. The format
follows Keep a Changelog and versions follow semantic versioning.

## [Unreleased]

## [0.1.0] - 2024-12-24

### Added

- Declaration-driven entity engine over SQLite: frozen append-only
  migrations with checksums, transactional writes with domain
  hooks, segregation of duties on approval states, exhaustive-or-
  refuse listing, set-based aggregates, and a hash-chained audit
  log with verification.
- Access control: roles and command categories, bootstrap owner,
  opt-in strict actors, PBKDF2 credential-required mode with strict
  password policy, scoped API tokens gating dispatch, and a
  security posture report with shared-host setup checklist.
- Observability: structured logging to stderr (JSON on request),
  environment-gated Sentry error tracking, Prometheus command and
  mutation metrics, and a health command.
- Bundle export with manifest and SHA-256, JSON-Schema-validated
  import with per-row refusals and lifecycle-state protection,
  per-entity CSV export, and checked optionally-encrypted backup
  and restore.
- Operational areas: suppliers and contracts, milk intake and
  quality, silos and pasteurisation, cultures and cheese vats,
  moulding, pressing and brining, aging and affinage, grading and
  yield, packaging and labelling, sales and invoicing, food safety
  and traceability, cleaning-in-place, maintenance, and finance
  basics — each with declarations, domain rules, special commands,
  and outcome tests.
- Generated command reference, architecture and operations guides,
  container image with healthcheck, and CI across Python 3.10-3.12
  with lint, format, EditorConfig, mypy strict, duplication gate,
  dependency audit, and coverage floor.
