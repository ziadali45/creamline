"""Frozen migration: commercial: price lists and quotations.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "price_entries" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "product_name" TEXT NOT NULL, "channel" TEXT NOT NULL, "price_cents" INTEGER NOT NULL, "effective_from" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_price_entries_status" ON "price_entries" (status)',
    'CREATE TABLE IF NOT EXISTS "quotations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer" TEXT NOT NULL, "quoted_on" TEXT NOT NULL, "valid_until" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_quotations_status" ON "quotations" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_quotations_customer" ON "quotations" ("customer")',
    'CREATE TABLE IF NOT EXISTS "quotation_lines" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "quotation" TEXT NOT NULL, "product_name" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_price_cents" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_quotation_lines_status" ON "quotation_lines" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_quotation_lines_quotation" ON "quotation_lines" ("quotation")',
)
