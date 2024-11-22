"""Frozen migration: journal, reconciliation, period close.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "journal_entries" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "posted_on" TEXT NOT NULL, "memo" TEXT NOT NULL, "source" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_journal_entries_status" ON "journal_entries" (status)',
    'CREATE TABLE IF NOT EXISTS "journal_lines" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "entry" TEXT NOT NULL, "account" TEXT NOT NULL, "debit_cents" INTEGER DEFAULT 0, "credit_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_journal_lines_status" ON "journal_lines" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_journal_lines_entry" ON "journal_lines" ("entry")',
    'CREATE TABLE IF NOT EXISTS "bank_reconciliations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "account_name" TEXT NOT NULL, "period" TEXT NOT NULL, "statement_balance_cents" INTEGER NOT NULL, "book_balance_cents" INTEGER NOT NULL, "reconciled_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_bank_reconciliations_status" ON "bank_reconciliations" (status)',
    'CREATE TABLE IF NOT EXISTS "reconciling_items" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "reconciliation" TEXT NOT NULL, "kind" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "expected_clear_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_reconciling_items_status" ON "reconciling_items" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_reconciling_items_reconciliation" ON "reconciling_items" ("reconciliation")',
    'CREATE TABLE IF NOT EXISTS "period_closes" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "period" TEXT NOT NULL UNIQUE, "closed_on" TEXT, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_period_closes_status" ON "period_closes" (status)',
)
