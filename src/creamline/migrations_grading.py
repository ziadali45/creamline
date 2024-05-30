"""Frozen migration: grading and yield.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "grade_assessments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "assessed_on" TEXT NOT NULL, "appearance_score" INTEGER NOT NULL, "texture_score" INTEGER NOT NULL, "flavour_score" INTEGER NOT NULL, "grade" TEXT NOT NULL, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_grade_assessments_status" ON "grade_assessments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_grade_assessments_wheel" ON "grade_assessments" ("wheel")',
    'CREATE TABLE IF NOT EXISTS "yield_records" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "batch" TEXT NOT NULL, "recorded_on" TEXT NOT NULL, "milk_volume_ml" INTEGER NOT NULL, "cheese_grams" INTEGER NOT NULL, "whey_ml" INTEGER DEFAULT 0, "yield_bp" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_yield_records_status" ON "yield_records" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_yield_records_batch" ON "yield_records" ("batch")',
    'CREATE TABLE IF NOT EXISTS "wheel_cuts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "cut_on" TEXT NOT NULL, "pieces" INTEGER NOT NULL, "total_grams" INTEGER NOT NULL, "waste_grams" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_cuts_status" ON "wheel_cuts" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_cuts_wheel" ON "wheel_cuts" ("wheel")',
    'CREATE TABLE IF NOT EXISTS "sample_tastings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "tasted_on" TEXT NOT NULL, "taster" TEXT NOT NULL, "score" INTEGER NOT NULL, "defects" TEXT, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_sample_tastings_status" ON "sample_tastings" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_sample_tastings_wheel" ON "sample_tastings" ("wheel")',
)
