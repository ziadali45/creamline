"""Frozen migration: milk intake and quality.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "milk_intakes" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier" TEXT NOT NULL, "received_on" TEXT NOT NULL, "volume_ml" INTEGER NOT NULL, "temperature_mdeg" INTEGER NOT NULL, "fat_bp" INTEGER DEFAULT 0, "protein_bp" INTEGER DEFAULT 0, "somatic_cell_count" INTEGER DEFAULT 0, "bacterial_count" INTEGER DEFAULT 0, "antibiotic" TEXT DEFAULT \'pending\', "tanker" TEXT, "seal_number" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_milk_intakes_status" ON "milk_intakes" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_milk_intakes_supplier" ON "milk_intakes" ("supplier")',
    'CREATE TABLE IF NOT EXISTS "intake_tests" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "intake" TEXT NOT NULL, "tested_on" TEXT NOT NULL, "test_type" TEXT NOT NULL, "result_value" INTEGER DEFAULT 0, "unit" TEXT, "passed" INTEGER DEFAULT 0, "method" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_intake_tests_status" ON "intake_tests" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_intake_tests_intake" ON "intake_tests" ("intake")',
    'CREATE TABLE IF NOT EXISTS "rejection_notices" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "intake" TEXT NOT NULL, "reason" TEXT NOT NULL, "notified_on" TEXT NOT NULL, "disposition" TEXT DEFAULT \'held\')',
    'CREATE INDEX IF NOT EXISTS "idx_rejection_notices_status" ON "rejection_notices" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_rejection_notices_intake" ON "rejection_notices" ("intake")',
)
