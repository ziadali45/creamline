"""Frozen migration: procurement: vendors, purchase orders, receipts.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "vendors" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "supplies" TEXT NOT NULL, "contact_email" TEXT, "payment_terms_days" INTEGER DEFAULT 30)',
    'CREATE INDEX IF NOT EXISTS "idx_vendors_status" ON "vendors" (status)',
    'CREATE TABLE IF NOT EXISTS "purchase_orders" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vendor" TEXT NOT NULL, "ordered_on" TEXT NOT NULL, "expected_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_purchase_orders_status" ON "purchase_orders" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_purchase_orders_vendor" ON "purchase_orders" ("vendor")',
    'CREATE TABLE IF NOT EXISTS "purchase_lines" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "purchase_order" TEXT NOT NULL, "description" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_price_cents" INTEGER NOT NULL, "received_units" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_purchase_lines_status" ON "purchase_lines" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_purchase_lines_purchase_order" ON "purchase_lines" ("purchase_order")',
    'CREATE TABLE IF NOT EXISTS "goods_receipts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "purchase_line" TEXT NOT NULL, "received_on" TEXT NOT NULL, "units" INTEGER NOT NULL, "lot_reference" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_goods_receipts_status" ON "goods_receipts" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_goods_receipts_purchase_line" ON "goods_receipts" ("purchase_line")',
)
