"""Frozen migration: temperature excursions, vehicle prechecks, delivery exceptions, fuel.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "temperature_excursions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "cold_store" TEXT NOT NULL, "started_on" TEXT NOT NULL, "started_at" TEXT NOT NULL, "ended_on" TEXT, "ended_at" TEXT, "peak_mdeg" INTEGER NOT NULL, "units_affected" INTEGER DEFAULT 0, "disposition" TEXT NOT NULL DEFAULT \'pending_assessment\', "assessed_by" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_temperature_excursions_status" ON "temperature_excursions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_temperature_excursions_cold_store" ON "temperature_excursions" ("cold_store")',
    'CREATE TABLE IF NOT EXISTS "vehicle_prechecks" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vehicle" TEXT NOT NULL, "checked_on" TEXT NOT NULL, "driver" TEXT NOT NULL, "fuel_bp" INTEGER, "tyres_ok" INTEGER DEFAULT 1, "lights_ok" INTEGER DEFAULT 1, "refrigeration_ok" INTEGER DEFAULT 1, "load_space_mdeg" INTEGER, "defects" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_vehicle_prechecks_status" ON "vehicle_prechecks" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_vehicle_prechecks_vehicle" ON "vehicle_prechecks" ("vehicle")',
    'CREATE TABLE IF NOT EXISTS "delivery_exceptions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "delivery_run" TEXT NOT NULL, "customer" TEXT NOT NULL, "exception_type" TEXT NOT NULL, "reported_on" TEXT NOT NULL, "units_affected" INTEGER DEFAULT 0, "credit_cents" INTEGER DEFAULT 0, "resolution" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_delivery_exceptions_status" ON "delivery_exceptions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_delivery_exceptions_delivery_run" ON "delivery_exceptions" ("delivery_run")',
    'CREATE INDEX IF NOT EXISTS "idx_delivery_exceptions_customer" ON "delivery_exceptions" ("customer")',
    'CREATE TABLE IF NOT EXISTS "fuel_purchases" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vehicle" TEXT NOT NULL, "purchased_on" TEXT NOT NULL, "litres_ml" INTEGER NOT NULL, "cost_cents" INTEGER NOT NULL, "odometer_km" INTEGER NOT NULL, "station" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_fuel_purchases_status" ON "fuel_purchases" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_fuel_purchases_vehicle" ON "fuel_purchases" ("vehicle")',
)
