"""Frozen migration: storage: culture propagations.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "culture_propagations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "parent" TEXT NOT NULL, "child_code" TEXT NOT NULL, "propagated_on" TEXT NOT NULL, "doses_produced" INTEGER NOT NULL, "child_expires_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_culture_propagations_status" ON "culture_propagations" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_culture_propagations_parent" ON "culture_propagations" ("parent")',
)
