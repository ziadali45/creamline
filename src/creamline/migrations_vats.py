"""Frozen migration: cheese vats and make sheets.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "cheese_vats" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "capacity_ml" INTEGER NOT NULL, "location" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_cheese_vats_status" ON "cheese_vats" (status)',
    'CREATE TABLE IF NOT EXISTS "vat_batches" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vat" TEXT NOT NULL, "cheese_style" TEXT NOT NULL, "started_on" TEXT NOT NULL, "milk_volume_ml" INTEGER NOT NULL, "milk_fat_bp" INTEGER DEFAULT 0, "milk_protein_bp" INTEGER DEFAULT 0, "expected_yield_bp" INTEGER DEFAULT 1000, "actual_cheese_grams" INTEGER DEFAULT 0, "whey_ml" INTEGER DEFAULT 0, "source_silo" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_vat_batches_status" ON "vat_batches" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_vat_batches_vat" ON "vat_batches" ("vat")',
    'CREATE INDEX IF NOT EXISTS "idx_vat_batches_source_silo" ON "vat_batches" ("source_silo")',
    'CREATE TABLE IF NOT EXISTS "make_sheets" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "batch" TEXT NOT NULL, "maker" TEXT NOT NULL, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_make_sheets_status" ON "make_sheets" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_make_sheets_batch" ON "make_sheets" ("batch")',
    'CREATE TABLE IF NOT EXISTS "make_steps" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "sheet" TEXT NOT NULL, "step_name" TEXT NOT NULL, "sequence" INTEGER NOT NULL, "planned_minutes" INTEGER DEFAULT 0, "actual_minutes" INTEGER DEFAULT 0, "temperature_mdeg" INTEGER, "ph_milli" INTEGER)',
    'CREATE INDEX IF NOT EXISTS "idx_make_steps_status" ON "make_steps" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_make_steps_sheet" ON "make_steps" ("sheet")',
    'CREATE TABLE IF NOT EXISTS "culture_doses" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "batch" TEXT NOT NULL, "culture" TEXT NOT NULL, "doses" INTEGER NOT NULL, "dosed_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_culture_doses_status" ON "culture_doses" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_culture_doses_batch" ON "culture_doses" ("batch")',
    'CREATE INDEX IF NOT EXISTS "idx_culture_doses_culture" ON "culture_doses" ("culture")',
)
