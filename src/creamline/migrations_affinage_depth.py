"""Frozen migration: cave readings, rind defects, wheel weighings.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "cave_readings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "room" TEXT NOT NULL, "recorded_on" TEXT NOT NULL, "temperature_mdeg" INTEGER NOT NULL, "humidity_bp" INTEGER NOT NULL, "source" TEXT NOT NULL DEFAULT \'manual\', "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_cave_readings_status" ON "cave_readings" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_cave_readings_room" ON "cave_readings" ("room")',
    'CREATE TABLE IF NOT EXISTS "rind_defects" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "defect_type" TEXT NOT NULL, "severity" TEXT NOT NULL, "detected_on" TEXT NOT NULL, "action_taken" TEXT, "resolved_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_rind_defects_status" ON "rind_defects" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_rind_defects_wheel" ON "rind_defects" ("wheel")',
    'CREATE TABLE IF NOT EXISTS "wheel_weighings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "weighed_on" TEXT NOT NULL, "weight_grams" INTEGER NOT NULL, "scale" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_weighings_status" ON "wheel_weighings" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_weighings_wheel" ON "wheel_weighings" ("wheel")',
)
