"""Frozen migration: workforce: staff, training, absence.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "staff_members" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "role" TEXT NOT NULL, "started_on" TEXT NOT NULL, "hourly_rate_cents" INTEGER DEFAULT 0, "food_hygiene_level" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_staff_members_status" ON "staff_members" (status)',
    'CREATE TABLE IF NOT EXISTS "training_records" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "staff" TEXT NOT NULL, "course" TEXT NOT NULL, "completed_on" TEXT NOT NULL, "expires_on" TEXT, "provider" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_training_records_status" ON "training_records" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_training_records_staff" ON "training_records" ("staff")',
    'CREATE TABLE IF NOT EXISTS "absences" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "staff" TEXT NOT NULL, "kind" TEXT NOT NULL, "starts_on" TEXT NOT NULL, "ends_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_absences_status" ON "absences" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_absences_staff" ON "absences" ("staff")',
)
