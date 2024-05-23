"""Frozen migration: aging and affinage.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "aging_rooms" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "capacity_wheels" INTEGER NOT NULL, "temperature_mdeg" INTEGER, "humidity_bp" INTEGER, "location" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_aging_rooms_status" ON "aging_rooms" (status)',
    'CREATE TABLE IF NOT EXISTS "cheese_wheels" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "run" TEXT NOT NULL, "room" TEXT NOT NULL, "weight_grams" INTEGER NOT NULL, "current_weight_grams" INTEGER DEFAULT 0, "made_on" TEXT NOT NULL, "min_age_days" INTEGER DEFAULT 60, "style" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_cheese_wheels_status" ON "cheese_wheels" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_cheese_wheels_run" ON "cheese_wheels" ("run")',
    'CREATE INDEX IF NOT EXISTS "idx_cheese_wheels_room" ON "cheese_wheels" ("room")',
    'CREATE TABLE IF NOT EXISTS "affinage_tasks" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "task_type" TEXT NOT NULL, "due_on" TEXT NOT NULL, "interval_days" INTEGER DEFAULT 7, "done_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_affinage_tasks_status" ON "affinage_tasks" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_affinage_tasks_wheel" ON "affinage_tasks" ("wheel")',
    'CREATE TABLE IF NOT EXISTS "rind_treatments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "treatment" TEXT NOT NULL, "treated_on" TEXT NOT NULL, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_rind_treatments_status" ON "rind_treatments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_rind_treatments_wheel" ON "rind_treatments" ("wheel")',
)
