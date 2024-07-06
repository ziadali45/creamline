"""Frozen migration: dairy: cream, butter, yoghurt, whey.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "cream_batches" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "silo" TEXT NOT NULL, "separated_on" TEXT NOT NULL, "input_ml" INTEGER NOT NULL, "cream_ml" INTEGER NOT NULL, "skim_ml" INTEGER NOT NULL, "fat_bp" INTEGER)',
    'CREATE INDEX IF NOT EXISTS "idx_cream_batches_status" ON "cream_batches" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_cream_batches_silo" ON "cream_batches" ("silo")',
    'CREATE TABLE IF NOT EXISTS "butter_churns" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "cream_batch" TEXT NOT NULL, "churned_on" TEXT NOT NULL, "butter_grams" INTEGER NOT NULL, "buttermilk_ml" INTEGER DEFAULT 0, "salt_bp" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_butter_churns_status" ON "butter_churns" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_butter_churns_cream_batch" ON "butter_churns" ("cream_batch")',
    'CREATE TABLE IF NOT EXISTS "yoghurt_batches" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "silo" TEXT NOT NULL, "culture" TEXT, "cultured_on" TEXT NOT NULL, "milk_ml" INTEGER NOT NULL, "incubation_minutes" INTEGER DEFAULT 0, "incubation_mdeg" INTEGER, "final_ph_milli" INTEGER)',
    'CREATE INDEX IF NOT EXISTS "idx_yoghurt_batches_status" ON "yoghurt_batches" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_yoghurt_batches_silo" ON "yoghurt_batches" ("silo")',
    'CREATE INDEX IF NOT EXISTS "idx_yoghurt_batches_culture" ON "yoghurt_batches" ("culture")',
    'CREATE TABLE IF NOT EXISTS "whey_batches" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "batch" TEXT NOT NULL, "collected_on" TEXT NOT NULL, "volume_ml" INTEGER NOT NULL, "protein_bp" INTEGER, "disposition" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_whey_batches_status" ON "whey_batches" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_whey_batches_batch" ON "whey_batches" ("batch")',
)
