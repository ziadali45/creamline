"""Frozen migration: suppliers, contracts, delivery slots.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "suppliers" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "region" TEXT, "contact_email" TEXT, "herd_size" INTEGER, "distance_km" INTEGER, "payment_terms_days" INTEGER DEFAULT 30, "certification" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_suppliers_status" ON "suppliers" (status)',
    'CREATE TABLE IF NOT EXISTS "contracts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier" TEXT NOT NULL, "starts_on" TEXT NOT NULL, "ends_on" TEXT NOT NULL, "base_price_cents_per_litre" INTEGER NOT NULL, "base_fat_bp" INTEGER DEFAULT 370, "base_protein_bp" INTEGER DEFAULT 320, "fat_premium_bp" INTEGER DEFAULT 0, "protein_premium_bp" INTEGER DEFAULT 0, "min_volume_ml" INTEGER DEFAULT 0, "max_volume_ml" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_contracts_status" ON "contracts" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_contracts_supplier" ON "contracts" ("supplier")',
    'CREATE TABLE IF NOT EXISTS "delivery_slots" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier" TEXT NOT NULL, "weekday" TEXT NOT NULL, "window_start" TEXT NOT NULL, "window_end" TEXT NOT NULL, "capacity_ml" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_delivery_slots_status" ON "delivery_slots" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_delivery_slots_supplier" ON "delivery_slots" ("supplier")',
)
