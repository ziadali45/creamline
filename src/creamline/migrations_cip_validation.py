"""Frozen migration: CIP recipes, validation runs, alarms, stock checks, rinse reuse.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "cip_recipes" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "circuit" TEXT NOT NULL, "chemical" TEXT NOT NULL, "target_concentration_bp" INTEGER NOT NULL, "tolerance_bp" INTEGER DEFAULT 1000, "min_temperature_mdeg" INTEGER NOT NULL, "contact_minutes" INTEGER NOT NULL, "rinse_ph_min_centi" INTEGER DEFAULT 650, "rinse_ph_max_centi" INTEGER DEFAULT 750)',
    'CREATE INDEX IF NOT EXISTS "idx_cip_recipes_status" ON "cip_recipes" (status)',
    'CREATE TABLE IF NOT EXISTS "cip_validation_runs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "recipe" TEXT NOT NULL, "equipment" TEXT NOT NULL, "run_on" TEXT NOT NULL, "measured_concentration_bp" INTEGER NOT NULL, "measured_temperature_mdeg" INTEGER NOT NULL, "contact_minutes_actual" INTEGER NOT NULL, "rinse_ph_centi" INTEGER NOT NULL, "passed" INTEGER DEFAULT 0, "operator" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_cip_validation_runs_status" ON "cip_validation_runs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_cip_validation_runs_recipe" ON "cip_validation_runs" ("recipe")',
    'CREATE INDEX IF NOT EXISTS "idx_cip_validation_runs_equipment" ON "cip_validation_runs" ("equipment")',
    'CREATE TABLE IF NOT EXISTS "cip_alarms" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "raised_on" TEXT NOT NULL, "raised_at" TEXT NOT NULL, "alarm_type" TEXT NOT NULL, "severity" TEXT NOT NULL, "cleared_on" TEXT, "action_taken" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_cip_alarms_status" ON "cip_alarms" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_cip_alarms_equipment" ON "cip_alarms" ("equipment")',
    'CREATE TABLE IF NOT EXISTS "chemical_stock_checks" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "lot" TEXT NOT NULL, "checked_on" TEXT NOT NULL, "counted_ml" INTEGER NOT NULL, "book_ml" INTEGER NOT NULL, "variance_ml" INTEGER NOT NULL, "counter" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_chemical_stock_checks_status" ON "chemical_stock_checks" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_chemical_stock_checks_lot" ON "chemical_stock_checks" ("lot")',
    'CREATE TABLE IF NOT EXISTS "rinse_water_reuses" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "recorded_on" TEXT NOT NULL, "recovered_ml" INTEGER NOT NULL, "reused_ml" INTEGER DEFAULT 0, "discharged_ml" INTEGER DEFAULT 0, "turbidity_ntu" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_rinse_water_reuses_status" ON "rinse_water_reuses" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_rinse_water_reuses_equipment" ON "rinse_water_reuses" ("equipment")',
)
