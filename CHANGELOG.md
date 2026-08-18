# Changelog

All notable changes to Creamline are recorded here. The format
follows Keep a Changelog and versions follow semantic versioning.

## [Unreleased]

## [1.0.0] - 2024-08-16

### Added

- Period integrity reports over existing records: moulding,
  vat, packaging, sales, dairy, recipe, storage, compliance,
  intake and finance integrity. Each agrees its records across
  the period, states cycle figures, previous period deltas,
  derivation basis and unrecorded figures as gaps rather than
  estimating them silently.

### Changed

- Report shapes and scenario seed tables are packed to their
  stated figures, and the coverage floor rises to the measured
  level.

## [0.8.0] - 2024-12-10

### Added

- Period integrity reports over existing records: route
  reconciliation, shelf-price, utility, plan, supplier,
  workforce, laboratory, affinage, export and workshop
  integrity. Each agrees its records across the period,
  states cycle figures, previous period deltas, derivation
  basis and unrecorded figures as gaps rather than
  estimating them silently.

### Changed

- Integrity and flow report shapes and scenario seed tables
  are packed to their stated figures, and the dunning
  sections live in their own module under the size cap.
- Laboratory instrument cells are typed mappings, removing
  a type-checker suppression.

## [0.7.0] - 2024-11-07

### Added

- Period flow reports over existing records: whey fulfilment,
  label compliance, handover chain, subscription flow, roster
  flow, water integrity, procurement cycle, input expiry, and
  recovery, retail, visitor, workshop, safety, commercial and
  operations flow. Each states its cycle figures, previous
  period deltas, derivation basis and unrecorded figures as
  gaps rather than estimating them silently.

### Changed

- The previous-period section shape shared by the flow reports
  has one home in the report envelope, and flow headlines are
  typed integer mappings so deltas read directly.
- Flow section builders use the shared `int_field` reader and
  `total_of` totals instead of per-module integer helpers.

## [0.6.0] - 2024-09-20

### Added

- Analytics reports over existing records: affinage tasks,
  calibration, cave ageing, compliance, expenses, gift-card
  flow, HACCP laboratory results, hygiene and pest control,
  journal postings, make process, market stalls, tasting
  panels, reconciliation, rind development, standing orders,
  vendor audits, and waste and carbon. Derivations and field
  gaps are stated in each report rather than estimated
  silently.
- A shared report envelope validating period, basis, sections
  and gaps for the analytics reports above.

### Changed

- Integer field helpers are named canonically at every call
  site (`int_field`, `stored_int_field`, `required_int_field`,
  `int_value`); the short per-module aliases are gone, so the
  missing-key semantics read directly from the call.
- Field totals in analytics reports go through the shared
  `total_of` helper instead of repeated summation expressions.

## [0.5.0] - 2024-08-10

### Added

- Analytics reports over existing records: access posture, audit
  trail, brine management, commercial pricing, culture
  propagation, dairy throughput and utilisation, grading, intake
  dock, laboratory, moulding, packaging, parts, payment tiers,
  quality, quotations, recipes, sales margin, storage,
  substitution, supplier reports, and workshop. Derivations and
  field gaps are stated in each report rather than estimated
  silently.
- A test guarding the pinned `requirements.txt` and
  `requirements-dev.txt` exports against drift from `uv.lock`,
  and a pip-only development setup beside the uv path.

### Changed

- Record integer coercion has one home in `units`:
  `int_field`, `stored_int_field`, `required_int_field` and
  `int_value` state their missing-key and text-parsing semantics
  distinctly, replacing the copied per-module helpers.
- Coverage floor raised to 95, the measured level at this
  release.

## [0.4.0] - 2024-06-23

### Added

- Supplier price schedules with approval-bound overlap refusal,
  transport levies, payment forecasts, supplier statements
  reconciled against payment lines, and contract renewals.
- Analytics reports over existing records: mass balance and fat
  recovery, affinage forecast, deviation closure, recall
  readiness, cold-chain severity and stability, fleet
  reliability, subscription cohorts and box margin, CIP
  validation trend and chemical efficiency, export lanes,
  visitor funnel, ageing migration, dunning effectiveness,
  competency coverage, labour cost, consent headroom, energy
  intensity, loyalty liability, shrink, supplier scorecard,
  and capacity forecast. Derivations and field gaps are stated
  in each report rather than estimated silently.

### Changed

- Unsupported completion shells raise a typed
  `unsupported_shell` error; coverage floor raised to 94.

## [0.3.0] - 2024-05-19

### Added

- Milk payment runs priced by composition with deductions and
  bonuses reconciling per supplier; make-sheet yield variance;
  HACCP monitoring points and readings; CIP validation runs,
  alarms, chemical stock and rinse-water reuse; cold-chain
  logger calibration, excursions and handovers; subscription
  fulfilment cycles, pauses and credits.
- Export packs, lines, pallets, inspections and temperature
  indicators with a shipping readiness gate; finance ageing
  with dunning, payment promises, write-offs, credit holds and
  struck snapshots; workforce training courses, sessions,
  enrolments writing training records, assessments and
  refresher plans.
- Discharge consents and results, monthly water balance,
  utility bills verified against contract arithmetic and demand
  peaks; supply agreements with milestones and rebate accrual,
  vendor audits and competitive tenders; retail price labels,
  stock transfers, customer returns, wastage and
  click-and-collect.
- Wheel reservations, affinage plans, cave excursions and
  grading panels; tour guides and assignments, visitor
  incidents and season passes; laboratory proficiency
  z-scores, instrument checks, allergen swabs, label proofs
  and microbiology results.

### Fixed

- `Store.adjust` can no longer jump a lifecycle or enter an
  approval state: status syncs must follow a declared edge or
  its reversal, and approval moves go through `transition()`
  with segregation of duties.
- Period and cross-entity reports batch their reads: journal
  lines, water readings, recipe trials, fulfilment lots, intake
  suppliers, label batches, consignment lots, and refresher
  staff are grouped from one scan each instead of querying
  per row.
- Import rows are validated against a closed schema: unknown
  keys are refused per row instead of being silently dropped,
  while exported system fields still round-trip.


## [0.2.0] - 2024-04-17

### Added

- Depth across the creamery: affinage cave readings, rind defects
  and wheel weighing; separator, butter, yoghurt and skim lines;
  corrective actions, recall drills, allergen changeovers and pest
  visits; CIP chemical dosing, downtime and boiler logs; cold-chain
  excursions, vehicle prechecks, delivery exceptions and fuel.
- Cheese-club pauses, credits, substitutions and gift liability;
  journal entries with balanced posting, bank reconciliation and
  period close; shift swaps, overtime, competency cover and
  timesheets; refrigerant, water, spill and effluent reporting.
- Visitor events and feedback, freight and customs; requisitions,
  supplier claims, stock counts and contract prices; complaints,
  retained samples, shelf-life and composition results; loyalty
  points, shop promotions and till reconciliation.
- Demand forecasts checked against packing, ingredient shortages,
  seasonal plans and vat reservations; discount agreements,
  governed price changes, sales targets and credit exposure;
  recipe trials, substitutions, make parameters, costings and
  controlled change requests; equipment inspections, tool loans
  and part receipts.
- A real uv.lock with requirements exported from it, CI lockfile
  verification, and health reporting wired through observability.
- Field help on declarations surfaces in generated CLI help.

### Changed

- Domain reads go through the store surface and silent-truncation
  limits were removed; the one remaining raw-SQL read is the
  commented safety trace BFS, whose frontier query the filter
  surface cannot express.
- Coverage floor raised from 92 to 93 at a measured 93.54%.

## [0.1.0] - 2024-03-19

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
