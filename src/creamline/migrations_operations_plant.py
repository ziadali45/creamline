"""Frozen migration: CIP chemical lots and doses, downtime, boiler logs.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "cip_chemical_lots" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "chemical" TEXT NOT NULL, "supplier" TEXT, "received_on" TEXT NOT NULL, "quantity_ml" INTEGER NOT NULL, "concentration_bp" INTEGER NOT NULL, "expires_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_cip_chemical_lots_status" ON "cip_chemical_lots" (status)',
    'CREATE TABLE IF NOT EXISTS "chemical_doses" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "cip_cycle" TEXT NOT NULL, "chemical_lot" TEXT NOT NULL, "dosed_ml" INTEGER NOT NULL, "solution_volume_ml" INTEGER NOT NULL, "target_concentration_bp" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_chemical_doses_status" ON "chemical_doses" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_chemical_doses_cip_cycle" ON "chemical_doses" ("cip_cycle")',
    'CREATE INDEX IF NOT EXISTS "idx_chemical_doses_chemical_lot" ON "chemical_doses" ("chemical_lot")',
    'CREATE TABLE IF NOT EXISTS "equipment_downtimes" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "started_on" TEXT NOT NULL, "started_at" TEXT NOT NULL, "ended_on" TEXT, "ended_at" TEXT, "cause" TEXT NOT NULL, "production_lost_ml" INTEGER DEFAULT 0, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_equipment_downtimes_status" ON "equipment_downtimes" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_equipment_downtimes_equipment" ON "equipment_downtimes" ("equipment")',
    'CREATE TABLE IF NOT EXISTS "boiler_logs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "logged_on" TEXT NOT NULL, "pressure_kpa" INTEGER NOT NULL, "water_level_bp" INTEGER NOT NULL, "blowdown_minutes" INTEGER DEFAULT 0, "treatment_ml" INTEGER DEFAULT 0, "operator" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_boiler_logs_status" ON "boiler_logs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_boiler_logs_equipment" ON "boiler_logs" ("equipment")',
)
