"""Frozen migration: safety: ATP hygiene swabs.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "atp_swabs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "swabbed_on" TEXT NOT NULL, "surface" TEXT NOT NULL, "rlu" INTEGER NOT NULL, "limit_rlu" INTEGER DEFAULT 150, "passed" INTEGER DEFAULT 0, "corrective_action" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_atp_swabs_status" ON "atp_swabs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_atp_swabs_equipment" ON "atp_swabs" ("equipment")',
)
