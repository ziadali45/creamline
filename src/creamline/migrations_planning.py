"""Frozen migration: planning: production plans and allocations.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "production_plans" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "week_start" TEXT NOT NULL, "style" TEXT NOT NULL, "target_wheels" INTEGER NOT NULL, "milk_budget_ml" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_production_plans_status" ON "production_plans" (status)',
    'CREATE TABLE IF NOT EXISTS "plan_allocations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "plan" TEXT NOT NULL, "vat" TEXT NOT NULL, "planned_on" TEXT NOT NULL, "milk_ml" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_plan_allocations_status" ON "plan_allocations" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_plan_allocations_plan" ON "plan_allocations" ("plan")',
    'CREATE INDEX IF NOT EXISTS "idx_plan_allocations_vat" ON "plan_allocations" ("vat")',
)
