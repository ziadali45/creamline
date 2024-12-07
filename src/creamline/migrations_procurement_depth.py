"""Frozen migration: requisitions, claims, stock counts, contract prices.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "purchase_requisitions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "requested_by" TEXT NOT NULL, "submitted_on" TEXT NOT NULL, "needed_on" TEXT NOT NULL, "description" TEXT NOT NULL, "estimated_cost_cents" INTEGER NOT NULL, "urgency" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_purchase_requisitions_status" ON "purchase_requisitions" (status)',
    'CREATE TABLE IF NOT EXISTS "supplier_claims" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vendor" TEXT NOT NULL, "purchase_order" TEXT, "claimed_on" TEXT NOT NULL, "kind" TEXT NOT NULL, "claim_amount_cents" INTEGER NOT NULL, "recovered_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_supplier_claims_status" ON "supplier_claims" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_supplier_claims_vendor" ON "supplier_claims" ("vendor")',
    'CREATE INDEX IF NOT EXISTS "idx_supplier_claims_purchase_order" ON "supplier_claims" ("purchase_order")',
    'CREATE TABLE IF NOT EXISTS "stock_counts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "counted_on" TEXT NOT NULL, "location" TEXT NOT NULL, "item" TEXT NOT NULL, "expected_units" INTEGER NOT NULL, "counted_units" INTEGER NOT NULL, "unit_cost_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_stock_counts_status" ON "stock_counts" (status)',
    'CREATE TABLE IF NOT EXISTS "contract_prices" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vendor" TEXT NOT NULL, "item" TEXT NOT NULL, "unit_price_cents" INTEGER NOT NULL, "starts_on" TEXT NOT NULL, "ends_on" TEXT NOT NULL, "minimum_units" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_contract_prices_status" ON "contract_prices" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_contract_prices_vendor" ON "contract_prices" ("vendor")',
)
