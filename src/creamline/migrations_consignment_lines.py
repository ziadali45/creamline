"""Frozen migration: visitors: consignment lines.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "consignment_lines" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "consignment" TEXT NOT NULL, "finished_lot" TEXT NOT NULL, "units" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_consignment_lines_status" ON "consignment_lines" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_consignment_lines_consignment" ON "consignment_lines" ("consignment")',
    'CREATE INDEX IF NOT EXISTS "idx_consignment_lines_finished_lot" ON "consignment_lines" ("finished_lot")',
)
