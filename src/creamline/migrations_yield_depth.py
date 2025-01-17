"""Frozen migration: yield investigations, curd loss, whey samples, deviations, turnarounds.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "yield_investigations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "batch" TEXT NOT NULL, "opened_on" TEXT NOT NULL, "variance_bp" INTEGER NOT NULL, "cause" TEXT NOT NULL, "owner" TEXT NOT NULL, "closed_on" TEXT, "finding" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_yield_investigations_status" ON "yield_investigations" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_yield_investigations_batch" ON "yield_investigations" ("batch")',
    'CREATE TABLE IF NOT EXISTS "curd_loss_records" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "batch" TEXT NOT NULL, "stage" TEXT NOT NULL, "lost_grams" INTEGER NOT NULL, "recovered_grams" INTEGER DEFAULT 0, "recorded_on" TEXT NOT NULL, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_curd_loss_records_status" ON "curd_loss_records" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_curd_loss_records_batch" ON "curd_loss_records" ("batch")',
    'CREATE TABLE IF NOT EXISTS "whey_quality_samples" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "batch" TEXT NOT NULL, "sampled_on" TEXT NOT NULL, "fat_bp" INTEGER DEFAULT 0, "protein_bp" INTEGER DEFAULT 0, "ph_milli" INTEGER, "disposition" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_whey_quality_samples_status" ON "whey_quality_samples" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_whey_quality_samples_batch" ON "whey_quality_samples" ("batch")',
    'CREATE TABLE IF NOT EXISTS "make_deviations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "sheet" TEXT NOT NULL, "step_name" TEXT NOT NULL, "planned_value" INTEGER NOT NULL, "actual_value" INTEGER NOT NULL, "unit" TEXT NOT NULL, "severity" TEXT NOT NULL, "action_taken" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_make_deviations_status" ON "make_deviations" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_make_deviations_sheet" ON "make_deviations" ("sheet")',
    'CREATE TABLE IF NOT EXISTS "vat_turnarounds" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vat" TEXT NOT NULL, "batch" TEXT NOT NULL, "drained_on" TEXT NOT NULL, "cleaned_on" TEXT NOT NULL, "next_fill_on" TEXT, "downtime_minutes" INTEGER DEFAULT 0, "cleaning" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_vat_turnarounds_status" ON "vat_turnarounds" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_vat_turnarounds_vat" ON "vat_turnarounds" ("vat")',
    'CREATE INDEX IF NOT EXISTS "idx_vat_turnarounds_batch" ON "vat_turnarounds" ("batch")',
)
