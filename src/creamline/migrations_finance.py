"""Frozen migration: finance: credit notes, VAT returns, bank lines.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "credit_notes" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "invoice" TEXT NOT NULL, "issued_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "reason" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_credit_notes_status" ON "credit_notes" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_credit_notes_invoice" ON "credit_notes" ("invoice")',
    'CREATE TABLE IF NOT EXISTS "vat_returns" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "period" TEXT NOT NULL, "output_tax_cents" INTEGER DEFAULT 0, "input_tax_cents" INTEGER DEFAULT 0, "filed_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_vat_returns_status" ON "vat_returns" (status)',
    'CREATE TABLE IF NOT EXISTS "bank_transactions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "booked_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "description" TEXT NOT NULL, "payment" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_bank_transactions_status" ON "bank_transactions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_bank_transactions_payment" ON "bank_transactions" ("payment")',
)
