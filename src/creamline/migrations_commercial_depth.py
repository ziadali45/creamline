"""Frozen migration: discounts, price changes, targets, terms.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "discount_agreements" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer" TEXT NOT NULL, "product_name" TEXT, "discount_bp" INTEGER NOT NULL, "minimum_units" INTEGER DEFAULT 1, "starts_on" TEXT NOT NULL, "ends_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_discount_agreements_status" ON "discount_agreements" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_discount_agreements_customer" ON "discount_agreements" ("customer")',
    'CREATE TABLE IF NOT EXISTS "price_change_requests" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "product_name" TEXT NOT NULL, "channel" TEXT NOT NULL, "current_price_cents" INTEGER NOT NULL, "proposed_price_cents" INTEGER NOT NULL, "effective_from" TEXT NOT NULL, "reason" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_price_change_requests_status" ON "price_change_requests" (status)',
    'CREATE TABLE IF NOT EXISTS "sales_targets" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "channel" TEXT NOT NULL, "period" TEXT NOT NULL, "target_cents" INTEGER NOT NULL, "target_units" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_sales_targets_status" ON "sales_targets" (status)',
    'CREATE TABLE IF NOT EXISTS "customer_termses" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer" TEXT NOT NULL, "credit_limit_cents" INTEGER NOT NULL, "payment_terms_days" INTEGER NOT NULL, "early_payment_discount_bp" INTEGER DEFAULT 0, "early_window_days" INTEGER DEFAULT 0, "effective_from" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_customer_termses_status" ON "customer_termses" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_customer_termses_customer" ON "customer_termses" ("customer")',
)
