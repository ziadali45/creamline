"""Frozen migration: refrigerant, water meters, spills, discharge.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "refrigerant_events" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "system_name" TEXT NOT NULL, "refrigerant" TEXT NOT NULL, "serviced_on" TEXT NOT NULL, "added_grams" INTEGER DEFAULT 0, "recovered_grams" INTEGER DEFAULT 0, "leak_found" INTEGER DEFAULT 0, "engineer" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_refrigerant_events_status" ON "refrigerant_events" (status)',
    'CREATE TABLE IF NOT EXISTS "water_meter_readings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "meter" TEXT NOT NULL, "read_on" TEXT NOT NULL, "reading_ml" INTEGER NOT NULL, "estimated" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_water_meter_readings_status" ON "water_meter_readings" (status)',
    'CREATE TABLE IF NOT EXISTS "chemical_spills" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "occurred_on" TEXT NOT NULL, "substance" TEXT NOT NULL, "volume_ml" INTEGER NOT NULL, "location" TEXT NOT NULL, "reached_drain" INTEGER DEFAULT 0, "authority_notified" INTEGER DEFAULT 0, "cleanup_cost_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_chemical_spills_status" ON "chemical_spills" (status)',
    'CREATE TABLE IF NOT EXISTS "effluent_discharges" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "discharged_on" TEXT NOT NULL, "volume_ml" INTEGER NOT NULL, "bod_mg_per_litre" INTEGER, "cod_mg_per_litre" INTEGER, "suspended_solids_mg_per_litre" INTEGER, "ph_centi" INTEGER)',
    'CREATE INDEX IF NOT EXISTS "idx_effluent_discharges_status" ON "effluent_discharges" (status)',
)
