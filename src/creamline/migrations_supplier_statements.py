"""Frozen migration: supplier price schedules, transport levies, forecasts, statements, renewals.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "price_schedules" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier" TEXT NOT NULL, "effective_from" TEXT NOT NULL, "effective_to" TEXT NOT NULL, "base_price_cents_per_litre" INTEGER NOT NULL, "fat_premium_bp" INTEGER DEFAULT 0, "protein_premium_bp" INTEGER DEFAULT 0, "seasonal_adjustment_bp" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_price_schedules_status" ON "price_schedules" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_price_schedules_supplier" ON "price_schedules" ("supplier")',
    'CREATE TABLE IF NOT EXISTS "transport_levies" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier" TEXT NOT NULL, "period" TEXT NOT NULL, "distance_km" INTEGER DEFAULT 0, "loads" INTEGER DEFAULT 0, "rate_cents_per_load_km" INTEGER DEFAULT 0, "amount_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_transport_levies_status" ON "transport_levies" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_transport_levies_supplier" ON "transport_levies" ("supplier")',
    'CREATE TABLE IF NOT EXISTS "payment_forecasts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier" TEXT NOT NULL, "period" TEXT NOT NULL, "forecast_volume_ml" INTEGER DEFAULT 0, "forecast_fat_bp" INTEGER DEFAULT 0, "forecast_protein_bp" INTEGER DEFAULT 0, "price_cents_per_litre" INTEGER NOT NULL, "forecast_cents" INTEGER DEFAULT 0, "basis" TEXT DEFAULT \'trailing_3m\')',
    'CREATE INDEX IF NOT EXISTS "idx_payment_forecasts_status" ON "payment_forecasts" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_payment_forecasts_supplier" ON "payment_forecasts" ("supplier")',
    'CREATE TABLE IF NOT EXISTS "supplier_statements" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier" TEXT NOT NULL, "period" TEXT NOT NULL, "opening_cents" INTEGER DEFAULT 0, "gross_cents" INTEGER DEFAULT 0, "deductions_cents" INTEGER DEFAULT 0, "bonuses_cents" INTEGER DEFAULT 0, "levies_cents" INTEGER DEFAULT 0, "paid_cents" INTEGER DEFAULT 0, "closing_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_supplier_statements_status" ON "supplier_statements" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_supplier_statements_supplier" ON "supplier_statements" ("supplier")',
    'CREATE TABLE IF NOT EXISTS "contract_renewals" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "contract" TEXT NOT NULL, "supplier" TEXT NOT NULL, "proposed_starts_on" TEXT NOT NULL, "proposed_ends_on" TEXT NOT NULL, "price_change_bp" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_contract_renewals_status" ON "contract_renewals" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_contract_renewals_contract" ON "contract_renewals" ("contract")',
    'CREATE INDEX IF NOT EXISTS "idx_contract_renewals_supplier" ON "contract_renewals" ("supplier")',
)
