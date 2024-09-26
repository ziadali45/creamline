"""Frozen migration: dairy: whey contracts.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "whey_contracts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "buyer" TEXT NOT NULL, "price_cents_per_1000l" INTEGER NOT NULL, "starts_on" TEXT NOT NULL, "ends_on" TEXT NOT NULL, "min_monthly_ml" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_whey_contracts_status" ON "whey_contracts" (status)',
)
