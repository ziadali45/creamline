"""Frozen migration: operations: energy contracts.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "energy_contracts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier_name" TEXT NOT NULL, "meter_reference" TEXT NOT NULL, "utility" TEXT NOT NULL, "unit_price_milli_cents" INTEGER NOT NULL, "standing_charge_cents_per_day" INTEGER DEFAULT 0, "renewable_bp" INTEGER DEFAULT 0, "starts_on" TEXT NOT NULL, "ends_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_energy_contracts_status" ON "energy_contracts" (status)',
)
