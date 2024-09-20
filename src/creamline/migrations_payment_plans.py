"""Frozen migration: finance: payment plans and instalments.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "payment_plans" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "invoice" TEXT NOT NULL, "total_cents" INTEGER NOT NULL, "instalments" INTEGER NOT NULL, "first_due_on" TEXT NOT NULL, "interval_days" INTEGER DEFAULT 30)',
    'CREATE INDEX IF NOT EXISTS "idx_payment_plans_status" ON "payment_plans" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_payment_plans_invoice" ON "payment_plans" ("invoice")',
    'CREATE TABLE IF NOT EXISTS "plan_instalments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "plan" TEXT NOT NULL, "sequence" INTEGER NOT NULL, "due_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "paid_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_plan_instalments_status" ON "plan_instalments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_plan_instalments_plan" ON "plan_instalments" ("plan")',
)
