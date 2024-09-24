"""Frozen migration: moulding: brine tests.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "brine_tests" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "brine" TEXT NOT NULL, "tested_on" TEXT NOT NULL, "concentration_bp" INTEGER NOT NULL, "ph_centi" INTEGER, "temperature_mdeg" INTEGER, "action" TEXT DEFAULT \'none\', "salt_added_grams" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_brine_tests_status" ON "brine_tests" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_brine_tests_brine" ON "brine_tests" ("brine")',
)
