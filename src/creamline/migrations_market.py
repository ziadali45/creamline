"""Frozen migration: market: stalls, sales, subscriptions, boxes.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "market_stalls" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "location" TEXT, "market_day" TEXT NOT NULL, "pitch_fee_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_market_stalls_status" ON "market_stalls" (status)',
    'CREATE TABLE IF NOT EXISTS "market_sales" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "stall" TEXT NOT NULL, "sold_on" TEXT NOT NULL, "product_name" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_price_cents" INTEGER NOT NULL, "payment_method" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_market_sales_status" ON "market_sales" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_market_sales_stall" ON "market_sales" ("stall")',
    'CREATE TABLE IF NOT EXISTS "subscription_plans" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "price_cents" INTEGER NOT NULL, "interval_days" INTEGER NOT NULL, "units_per_box" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_subscription_plans_status" ON "subscription_plans" (status)',
    'CREATE TABLE IF NOT EXISTS "subscriptions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer" TEXT NOT NULL, "plan" TEXT NOT NULL, "started_on" TEXT NOT NULL, "next_box_on" TEXT NOT NULL, "boxes_sent" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_subscriptions_status" ON "subscriptions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_subscriptions_customer" ON "subscriptions" ("customer")',
    'CREATE INDEX IF NOT EXISTS "idx_subscriptions_plan" ON "subscriptions" ("plan")',
    'CREATE TABLE IF NOT EXISTS "subscription_boxes" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "subscription" TEXT NOT NULL, "packed_on" TEXT NOT NULL, "units" INTEGER NOT NULL, "price_cents" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_subscription_boxes_status" ON "subscription_boxes" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_subscription_boxes_subscription" ON "subscription_boxes" ("subscription")',
)
