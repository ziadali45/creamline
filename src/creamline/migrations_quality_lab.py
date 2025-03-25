"""Frozen migration: lab proficiency, instrument checks, allergen swabs, label proofs, micro results.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "lab_proficiencies" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "scheme" TEXT NOT NULL, "round_on" TEXT NOT NULL, "analyte" TEXT NOT NULL, "assigned_milli" INTEGER NOT NULL, "measured_milli" INTEGER NOT NULL, "sd_milli" INTEGER NOT NULL, "z_score_milli" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_lab_proficiencies_status" ON "lab_proficiencies" (status)',
    'CREATE TABLE IF NOT EXISTS "instrument_checks" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "instrument" TEXT NOT NULL, "checked_on" TEXT NOT NULL, "reference_milli" INTEGER NOT NULL, "reading_milli" INTEGER NOT NULL, "tolerance_milli" INTEGER NOT NULL, "checked_by" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_instrument_checks_status" ON "instrument_checks" (status)',
    'CREATE TABLE IF NOT EXISTS "allergen_swabs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "location" TEXT NOT NULL, "swabbed_on" TEXT NOT NULL, "allergen" TEXT NOT NULL, "result" TEXT NOT NULL, "corrective_action" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_allergen_swabs_status" ON "allergen_swabs" (status)',
    'CREATE TABLE IF NOT EXISTS "label_proofs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "product_name" TEXT NOT NULL, "label_version" INTEGER NOT NULL, "proofed_on" TEXT NOT NULL, "proofed_by" TEXT NOT NULL, "allergens_declared" INTEGER NOT NULL, "nutrition_declared" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_label_proofs_status" ON "label_proofs" (status)',
    'CREATE TABLE IF NOT EXISTS "micro_results" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "sample_reference" TEXT NOT NULL, "organism" TEXT NOT NULL, "sampled_on" TEXT NOT NULL, "count_cfu" INTEGER NOT NULL, "limit_cfu" INTEGER NOT NULL, "lab_name" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_micro_results_status" ON "micro_results" (status)',
)
