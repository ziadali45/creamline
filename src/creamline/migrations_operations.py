"""Frozen migration: operations: equipment, CIP, maintenance, utilities, shifts.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "equipment" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "kind" TEXT NOT NULL, "location" TEXT, "installed_on" TEXT, "service_interval_days" INTEGER DEFAULT 90, "last_serviced_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_equipment_status" ON "equipment" (status)',
    'CREATE TABLE IF NOT EXISTS "cip_cycles" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "cycle_on" TEXT NOT NULL, "caustic_bp" INTEGER, "temperature_mdeg" INTEGER, "duration_minutes" INTEGER, "rinse_ph_centi" INTEGER)',
    'CREATE INDEX IF NOT EXISTS "idx_cip_cycles_status" ON "cip_cycles" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_cip_cycles_equipment" ON "cip_cycles" ("equipment")',
    'CREATE TABLE IF NOT EXISTS "maintenance_tasks" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "task_type" TEXT NOT NULL, "due_on" TEXT NOT NULL, "interval_days" INTEGER DEFAULT 0, "done_on" TEXT, "cost_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_maintenance_tasks_status" ON "maintenance_tasks" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_maintenance_tasks_equipment" ON "maintenance_tasks" ("equipment")',
    'CREATE TABLE IF NOT EXISTS "utility_readings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "utility" TEXT NOT NULL, "reading_on" TEXT NOT NULL, "quantity" INTEGER NOT NULL, "cost_cents" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_utility_readings_status" ON "utility_readings" (status)',
    'CREATE TABLE IF NOT EXISTS "shifts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "staff_name" TEXT NOT NULL, "role" TEXT NOT NULL, "shift_on" TEXT NOT NULL, "starts_at" TEXT NOT NULL, "ends_at" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_shifts_status" ON "shifts" (status)',
)
