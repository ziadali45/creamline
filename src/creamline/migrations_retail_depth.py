"""Frozen migration: loyalty, promotions, till reconciliation.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "loyalty_members" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "email" TEXT, "joined_on" TEXT NOT NULL, "points_balance" INTEGER DEFAULT 0, "tier" TEXT DEFAULT \'bronze\')',
    'CREATE INDEX IF NOT EXISTS "idx_loyalty_members_status" ON "loyalty_members" (status)',
    'CREATE TABLE IF NOT EXISTS "loyalty_transactions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "member" TEXT NOT NULL, "transacted_on" TEXT NOT NULL, "kind" TEXT NOT NULL, "points" INTEGER NOT NULL, "spend_cents" INTEGER DEFAULT 0, "note" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_loyalty_transactions_status" ON "loyalty_transactions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_loyalty_transactions_member" ON "loyalty_transactions" ("member")',
    'CREATE TABLE IF NOT EXISTS "shop_promotions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "product_name" TEXT, "starts_on" TEXT NOT NULL, "ends_on" TEXT NOT NULL, "discount_bp" INTEGER NOT NULL, "minimum_spend_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_shop_promotions_status" ON "shop_promotions" (status)',
    'CREATE TABLE IF NOT EXISTS "till_reconciliations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "till" TEXT NOT NULL, "business_on" TEXT NOT NULL, "expected_cents" INTEGER NOT NULL, "cash_cents" INTEGER NOT NULL, "card_cents" INTEGER NOT NULL, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_till_reconciliations_status" ON "till_reconciliations" (status)',
)
