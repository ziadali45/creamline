"""Frozen migration: packaging: label reprints.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "label_reprints" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "label_batch" TEXT NOT NULL, "units" INTEGER NOT NULL, "reason" TEXT NOT NULL, "reprinted_on" TEXT NOT NULL, "note" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_label_reprints_status" ON "label_reprints" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_label_reprints_label_batch" ON "label_reprints" ("label_batch")',
)
