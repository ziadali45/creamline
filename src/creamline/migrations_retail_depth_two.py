"""Frozen migration: price labels, transfers, returns, wastage, click-collect.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "price_labels" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "product_name" TEXT NOT NULL, "price_cents" INTEGER NOT NULL, "effective_from" TEXT NOT NULL, "effective_to" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_price_labels_status" ON "price_labels" (status)',
    'CREATE TABLE IF NOT EXISTS "stock_transfers" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "from_location" TEXT NOT NULL, "to_location" TEXT NOT NULL, "product_name" TEXT NOT NULL, "units" INTEGER NOT NULL, "transferred_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_stock_transfers_status" ON "stock_transfers" (status)',
    'CREATE TABLE IF NOT EXISTS "customer_returns" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "product_name" TEXT NOT NULL, "returned_on" TEXT NOT NULL, "units" INTEGER NOT NULL, "refund_cents" INTEGER NOT NULL, "reason" TEXT NOT NULL, "condition" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_customer_returns_status" ON "customer_returns" (status)',
    'CREATE TABLE IF NOT EXISTS "shop_wastages" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "product_name" TEXT NOT NULL, "wasted_on" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_cost_cents" INTEGER NOT NULL, "reason" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_shop_wastages_status" ON "shop_wastages" (status)',
    'CREATE TABLE IF NOT EXISTS "click_collect_orders" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer_name" TEXT NOT NULL, "ordered_on" TEXT NOT NULL, "collect_on" TEXT NOT NULL, "total_cents" INTEGER NOT NULL, "units" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_click_collect_orders_status" ON "click_collect_orders" (status)',
)
