"""Frozen migration: loggers, readings, excursion assessments, vehicle checks, handovers.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "temperature_loggers" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "serial" TEXT NOT NULL UNIQUE, "cold_store" TEXT NOT NULL, "calibrated_on" TEXT NOT NULL, "calibration_due_on" TEXT NOT NULL, "offset_mdeg" INTEGER DEFAULT 0, "interval_minutes" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_temperature_loggers_status" ON "temperature_loggers" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_temperature_loggers_cold_store" ON "temperature_loggers" ("cold_store")',
    'CREATE TABLE IF NOT EXISTS "logger_readings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "logger" TEXT NOT NULL, "recorded_on" TEXT NOT NULL, "recorded_at" TEXT NOT NULL, "temperature_mdeg" INTEGER NOT NULL, "corrected_mdeg" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_logger_readings_status" ON "logger_readings" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_logger_readings_logger" ON "logger_readings" ("logger")',
    'CREATE TABLE IF NOT EXISTS "excursion_assessments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "excursion" TEXT NOT NULL, "assessed_on" TEXT NOT NULL, "mean_kinetic_mdeg" INTEGER NOT NULL, "minutes_above_limit" INTEGER NOT NULL, "product_at_risk_grams" INTEGER DEFAULT 0, "product_disposition" TEXT NOT NULL, "rationale" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_excursion_assessments_status" ON "excursion_assessments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_excursion_assessments_excursion" ON "excursion_assessments" ("excursion")',
    'CREATE TABLE IF NOT EXISTS "vehicle_temperature_checks" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vehicle" TEXT NOT NULL, "checked_on" TEXT NOT NULL, "checked_at" TEXT NOT NULL, "setpoint_mdeg" INTEGER NOT NULL, "actual_mdeg" INTEGER NOT NULL, "within_band" INTEGER DEFAULT 0, "checker" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_vehicle_temperature_checks_status" ON "vehicle_temperature_checks" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_vehicle_temperature_checks_vehicle" ON "vehicle_temperature_checks" ("vehicle")',
    'CREATE TABLE IF NOT EXISTS "cold_chain_handovers" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "shipment" TEXT NOT NULL, "handed_over_on" TEXT NOT NULL, "from_party" TEXT NOT NULL, "to_party" TEXT NOT NULL, "temperature_mdeg" INTEGER NOT NULL, "seal_number" TEXT, "dispute_note" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_cold_chain_handovers_status" ON "cold_chain_handovers" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_cold_chain_handovers_shipment" ON "cold_chain_handovers" ("shipment")',
)
