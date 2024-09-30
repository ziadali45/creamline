"""Frozen migration: packaging: pallet movements.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "pallet_movements" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "pallet" TEXT NOT NULL, "from_location" TEXT NOT NULL, "to_location" TEXT NOT NULL, "moved_on" TEXT NOT NULL, "reason" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_pallet_movements_status" ON "pallet_movements" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_pallet_movements_pallet" ON "pallet_movements" ("pallet")',
)
