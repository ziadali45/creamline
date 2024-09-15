"""Frozen migration: sales: standing orders.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "standing_orders" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer" TEXT NOT NULL, "product_name" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_price_cents" INTEGER NOT NULL, "weekday" TEXT NOT NULL, "starts_on" TEXT NOT NULL, "ends_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_standing_orders_status" ON "standing_orders" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_standing_orders_customer" ON "standing_orders" ("customer")',
)
