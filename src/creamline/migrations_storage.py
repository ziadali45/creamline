"""Frozen migration: silos and pasteurisation.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "silos" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "capacity_ml" INTEGER NOT NULL, "current_ml" INTEGER DEFAULT 0, "contents" TEXT DEFAULT \'empty\', "location" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_silos_status" ON "silos" (status)',
    'CREATE TABLE IF NOT EXISTS "silo_transfers" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "from_silo" TEXT, "to_silo" TEXT NOT NULL, "intake" TEXT, "volume_ml" INTEGER NOT NULL, "transferred_on" TEXT NOT NULL, "note" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_silo_transfers_status" ON "silo_transfers" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_silo_transfers_from_silo" ON "silo_transfers" ("from_silo")',
    'CREATE INDEX IF NOT EXISTS "idx_silo_transfers_to_silo" ON "silo_transfers" ("to_silo")',
    'CREATE INDEX IF NOT EXISTS "idx_silo_transfers_intake" ON "silo_transfers" ("intake")',
    'CREATE TABLE IF NOT EXISTS "pasteurisation_runs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "silo" TEXT NOT NULL, "run_on" TEXT NOT NULL, "method" TEXT DEFAULT \'htst\', "temperature_mdeg" INTEGER NOT NULL, "hold_seconds" INTEGER NOT NULL, "volume_ml" INTEGER NOT NULL, "operator_note" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_pasteurisation_runs_status" ON "pasteurisation_runs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_pasteurisation_runs_silo" ON "pasteurisation_runs" ("silo")',
    'CREATE TABLE IF NOT EXISTS "starter_cultures" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "supplier_name" TEXT, "received_on" TEXT NOT NULL, "expires_on" TEXT NOT NULL, "doses" INTEGER DEFAULT 0, "storage_temperature_mdeg" INTEGER, "strain" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_starter_cultures_status" ON "starter_cultures" (status)',
    'CREATE TABLE IF NOT EXISTS "rennet_lots" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "strength_imcu" INTEGER DEFAULT 0, "received_on" TEXT NOT NULL, "expires_on" TEXT NOT NULL, "remaining_ml" INTEGER DEFAULT 0, "source" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_rennet_lots_status" ON "rennet_lots" (status)',
)
