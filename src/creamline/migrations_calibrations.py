"""Frozen migration: operations: calibration records.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "calibration_records" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "calibrated_on" TEXT NOT NULL, "due_on" TEXT NOT NULL, "result" TEXT NOT NULL, "certificate_reference" TEXT, "provider" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_calibration_records_status" ON "calibration_records" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_calibration_records_equipment" ON "calibration_records" ("equipment")',
)
