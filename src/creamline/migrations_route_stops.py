"""Frozen migration: distribution: route stops.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "cold_stores" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "location" TEXT, "capacity_pallets" INTEGER DEFAULT 0, "target_mdeg" INTEGER DEFAULT 4000)',
    'CREATE INDEX IF NOT EXISTS "idx_cold_stores_status" ON "cold_stores" (status)',
    'CREATE TABLE IF NOT EXISTS "temperature_logs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "cold_store" TEXT NOT NULL, "logged_on" TEXT NOT NULL, "temperature_mdeg" INTEGER NOT NULL, "logger" TEXT, "corrective_action" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_temperature_logs_status" ON "temperature_logs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_temperature_logs_cold_store" ON "temperature_logs" ("cold_store")',
    'CREATE TABLE IF NOT EXISTS "vehicles" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "registration" TEXT NOT NULL UNIQUE, "kind" TEXT NOT NULL, "capacity_grams" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_vehicles_status" ON "vehicles" (status)',
    'CREATE TABLE IF NOT EXISTS "delivery_runs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vehicle" TEXT NOT NULL, "run_on" TEXT NOT NULL, "driver" TEXT NOT NULL, "route_name" TEXT, "departed_at" TEXT, "returned_at" TEXT, "return_temperature_mdeg" INTEGER)',
    'CREATE INDEX IF NOT EXISTS "idx_delivery_runs_status" ON "delivery_runs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_delivery_runs_vehicle" ON "delivery_runs" ("vehicle")',
    'CREATE TABLE IF NOT EXISTS "shipments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "delivery_run" TEXT NOT NULL, "customer" TEXT NOT NULL, "finished_lot" TEXT NOT NULL, "units" INTEGER NOT NULL, "delivered_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_shipments_status" ON "shipments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_shipments_delivery_run" ON "shipments" ("delivery_run")',
    'CREATE INDEX IF NOT EXISTS "idx_shipments_customer" ON "shipments" ("customer")',
    'CREATE INDEX IF NOT EXISTS "idx_shipments_finished_lot" ON "shipments" ("finished_lot")',
    'CREATE TABLE IF NOT EXISTS "route_stops" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "delivery_run" TEXT NOT NULL, "customer" TEXT NOT NULL, "sequence" INTEGER NOT NULL, "planned_units" INTEGER NOT NULL, "delivered_units" INTEGER DEFAULT 0, "arrived_at" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_route_stops_status" ON "route_stops" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_route_stops_delivery_run" ON "route_stops" ("delivery_run")',
    'CREATE INDEX IF NOT EXISTS "idx_route_stops_customer" ON "route_stops" ("customer")',
)
