"""Frozen migration: environment: carbon records.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "carbon_records" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "period" TEXT NOT NULL, "scope" TEXT NOT NULL, "source" TEXT NOT NULL, "kg_co2e" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_carbon_records_status" ON "carbon_records" (status)',
)
