"""Frozen migration: milk payment runs, lines, deductions, bonuses, advices.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "milk_payment_runs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "period" TEXT NOT NULL, "run_on" TEXT NOT NULL, "total_cents" INTEGER DEFAULT 0, "supplier_count" INTEGER DEFAULT 0, "load_count" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_milk_payment_runs_status" ON "milk_payment_runs" (status)',
    'CREATE TABLE IF NOT EXISTS "supplier_payment_lines" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "run" TEXT NOT NULL, "supplier" TEXT NOT NULL, "loads" INTEGER DEFAULT 0, "volume_ml" INTEGER DEFAULT 0, "weighted_fat_bp" INTEGER DEFAULT 0, "weighted_protein_bp" INTEGER DEFAULT 0, "gross_cents" INTEGER DEFAULT 0, "deductions_cents" INTEGER DEFAULT 0, "bonus_cents" INTEGER DEFAULT 0, "net_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_supplier_payment_lines_status" ON "supplier_payment_lines" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_supplier_payment_lines_run" ON "supplier_payment_lines" ("run")',
    'CREATE INDEX IF NOT EXISTS "idx_supplier_payment_lines_supplier" ON "supplier_payment_lines" ("supplier")',
    'CREATE TABLE IF NOT EXISTS "quality_deductions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier" TEXT NOT NULL, "period" TEXT NOT NULL, "reason" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "loads_affected" INTEGER DEFAULT 0, "evidence" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_quality_deductions_status" ON "quality_deductions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_quality_deductions_supplier" ON "quality_deductions" ("supplier")',
    'CREATE TABLE IF NOT EXISTS "volume_bonuses" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "supplier" TEXT NOT NULL, "period" TEXT NOT NULL, "threshold_ml" INTEGER NOT NULL, "delivered_ml" INTEGER DEFAULT 0, "rate_cents_per_litre" INTEGER DEFAULT 0, "earned_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_volume_bonuses_status" ON "volume_bonuses" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_volume_bonuses_supplier" ON "volume_bonuses" ("supplier")',
    'CREATE TABLE IF NOT EXISTS "payment_advices" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "line" TEXT NOT NULL, "issued_on" TEXT NOT NULL, "method" TEXT NOT NULL, "reference" TEXT NOT NULL, "acknowledged_on" TEXT, "dispute_reason" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_payment_advices_status" ON "payment_advices" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_payment_advices_line" ON "payment_advices" ("line")',
)
