"""Frozen migration: aging: wheel movements.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "wheel_movements" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "from_room" TEXT NOT NULL, "to_room" TEXT NOT NULL, "moved_on" TEXT NOT NULL, "reason" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_movements_status" ON "wheel_movements" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_movements_wheel" ON "wheel_movements" ("wheel")',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_movements_from_room" ON "wheel_movements" ("from_room")',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_movements_to_room" ON "wheel_movements" ("to_room")',
)
