"""Frozen migration: sales and finance basics.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "customers" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "channel" TEXT DEFAULT \'wholesale\', "email" TEXT, "payment_terms_days" INTEGER DEFAULT 14, "credit_limit_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_customers_status" ON "customers" (status)',
    'CREATE TABLE IF NOT EXISTS "sales_orders" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer" TEXT NOT NULL, "ordered_on" TEXT NOT NULL, "due_on" TEXT, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_sales_orders_status" ON "sales_orders" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_sales_orders_customer" ON "sales_orders" ("customer")',
    'CREATE TABLE IF NOT EXISTS "order_lines" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "order" TEXT NOT NULL, "product_name" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_price_cents" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_order_lines_status" ON "order_lines" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_order_lines_order" ON "order_lines" ("order")',
    'CREATE TABLE IF NOT EXISTS "invoices" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer" TEXT NOT NULL, "order" TEXT, "issued_on" TEXT NOT NULL, "due_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "paid_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_invoices_status" ON "invoices" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_invoices_customer" ON "invoices" ("customer")',
    'CREATE INDEX IF NOT EXISTS "idx_invoices_order" ON "invoices" ("order")',
    'CREATE TABLE IF NOT EXISTS "payments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "invoice" TEXT NOT NULL, "paid_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "method" TEXT DEFAULT \'bank\')',
    'CREATE INDEX IF NOT EXISTS "idx_payments_status" ON "payments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_payments_invoice" ON "payments" ("invoice")',
    'CREATE TABLE IF NOT EXISTS "expenses" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "category" TEXT NOT NULL, "incurred_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "supplier_name" TEXT, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_expenses_status" ON "expenses" (status)',
)
