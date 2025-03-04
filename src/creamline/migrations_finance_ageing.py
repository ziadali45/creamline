"""Frozen migration: dunning, promises, write-offs, credit holds, ageing.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "dunning_notices" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "invoice" TEXT NOT NULL, "sent_on" TEXT NOT NULL, "level" INTEGER NOT NULL, "channel" TEXT NOT NULL, "fee_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_dunning_notices_status" ON "dunning_notices" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_dunning_notices_invoice" ON "dunning_notices" ("invoice")',
    'CREATE TABLE IF NOT EXISTS "payment_promises" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "invoice" TEXT NOT NULL, "promised_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "contact" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_payment_promises_status" ON "payment_promises" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_payment_promises_invoice" ON "payment_promises" ("invoice")',
    'CREATE TABLE IF NOT EXISTS "bad_debt_write_offs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "invoice" TEXT NOT NULL, "proposed_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "reason" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_bad_debt_write_offs_status" ON "bad_debt_write_offs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_bad_debt_write_offs_invoice" ON "bad_debt_write_offs" ("invoice")',
    'CREATE TABLE IF NOT EXISTS "credit_holds" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer" TEXT NOT NULL, "placed_on" TEXT NOT NULL, "reason" TEXT NOT NULL, "overdue_cents_at_placement" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_credit_holds_status" ON "credit_holds" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_credit_holds_customer" ON "credit_holds" ("customer")',
    'CREATE TABLE IF NOT EXISTS "ageing_snapshots" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "as_of" TEXT NOT NULL, "current_cents" INTEGER DEFAULT 0, "days_1_30_cents" INTEGER DEFAULT 0, "days_31_60_cents" INTEGER DEFAULT 0, "days_61_90_cents" INTEGER DEFAULT 0, "over_90_cents" INTEGER DEFAULT 0, "total_cents" INTEGER NOT NULL, "open_invoices" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_ageing_snapshots_status" ON "ageing_snapshots" (status)',
)
