"""Frozen migration: discharge consents, results, water balance, utility bills, peaks.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "discharge_consents" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "parameter" TEXT NOT NULL, "limit_max" INTEGER NOT NULL, "limit_min" INTEGER, "unit" TEXT NOT NULL, "valid_from" TEXT NOT NULL, "valid_to" TEXT NOT NULL, "authority" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_discharge_consents_status" ON "discharge_consents" (status)',
    'CREATE TABLE IF NOT EXISTS "consent_results" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "consent" TEXT NOT NULL, "sampled_on" TEXT NOT NULL, "measured_value" INTEGER NOT NULL, "laboratory" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_consent_results_status" ON "consent_results" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_consent_results_consent" ON "consent_results" ("consent")',
    'CREATE TABLE IF NOT EXISTS "water_balances" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "period" TEXT NOT NULL, "intake_ml" INTEGER NOT NULL, "process_ml" INTEGER NOT NULL, "cip_ml" INTEGER NOT NULL, "domestic_ml" INTEGER NOT NULL, "effluent_ml" INTEGER NOT NULL, "unaccounted_ml" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_water_balances_status" ON "water_balances" (status)',
    'CREATE TABLE IF NOT EXISTS "utility_bills" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "contract" TEXT NOT NULL, "period" TEXT NOT NULL, "units" INTEGER NOT NULL, "billed_cents" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_utility_bills_status" ON "utility_bills" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_utility_bills_contract" ON "utility_bills" ("contract")',
    'CREATE TABLE IF NOT EXISTS "demand_peaks" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "utility" TEXT NOT NULL, "occurred_on" TEXT NOT NULL, "peak_units" INTEGER NOT NULL, "duration_minutes" INTEGER NOT NULL, "cause" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_demand_peaks_status" ON "demand_peaks" (status)',
)
