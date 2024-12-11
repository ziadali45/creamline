"""Frozen migration: complaints, retained samples, shelf life, composition.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "customer_complaints" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "complainant" TEXT NOT NULL, "received_on" TEXT NOT NULL, "product_name" TEXT NOT NULL, "lot_reference" TEXT, "category" TEXT NOT NULL, "severity" TEXT NOT NULL, "description" TEXT NOT NULL, "resolved_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_customer_complaints_status" ON "customer_complaints" (status)',
    'CREATE TABLE IF NOT EXISTS "retained_samples" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "finished_lot" TEXT NOT NULL, "sampled_on" TEXT NOT NULL, "quantity_grams" INTEGER NOT NULL, "storage_location" TEXT NOT NULL, "retain_until" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_retained_samples_status" ON "retained_samples" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_retained_samples_finished_lot" ON "retained_samples" ("finished_lot")',
    'CREATE TABLE IF NOT EXISTS "shelf_life_tests" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "product_name" TEXT NOT NULL, "started_on" TEXT NOT NULL, "target_days" INTEGER NOT NULL, "storage_mdeg" INTEGER, "packs_tested" INTEGER DEFAULT 1, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_shelf_life_tests_status" ON "shelf_life_tests" (status)',
    'CREATE TABLE IF NOT EXISTS "composition_results" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "sample_reference" TEXT NOT NULL, "test_type" TEXT NOT NULL, "sampled_on" TEXT NOT NULL, "result_milli" INTEGER NOT NULL, "limit_milli" INTEGER NOT NULL, "within_spec" INTEGER NOT NULL, "lab_name" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_composition_results_status" ON "composition_results" (status)',
)
