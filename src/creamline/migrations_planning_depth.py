"""Frozen migration: forecasts, ingredients, seasonal plans, reservations.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "demand_forecasts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "style" TEXT NOT NULL, "period" TEXT NOT NULL, "forecast_units" INTEGER NOT NULL, "confidence_bp" INTEGER DEFAULT 5000, "based_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_demand_forecasts_status" ON "demand_forecasts" (status)',
    'CREATE TABLE IF NOT EXISTS "ingredient_requirements" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "plan" TEXT NOT NULL, "ingredient" TEXT NOT NULL, "required_grams" INTEGER NOT NULL, "available_grams" INTEGER DEFAULT 0, "needed_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_ingredient_requirements_status" ON "ingredient_requirements" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_ingredient_requirements_plan" ON "ingredient_requirements" ("plan")',
    'CREATE TABLE IF NOT EXISTS "seasonal_plans" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "season" TEXT NOT NULL, "year" INTEGER NOT NULL, "style" TEXT NOT NULL, "target_wheels" INTEGER NOT NULL, "milk_budget_ml" INTEGER NOT NULL, "expected_revenue_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_seasonal_plans_status" ON "seasonal_plans" (status)',
    'CREATE TABLE IF NOT EXISTS "capacity_reservations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vat" TEXT NOT NULL, "reserved_on" TEXT NOT NULL, "milk_ml" INTEGER NOT NULL, "purpose" TEXT NOT NULL, "style" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_capacity_reservations_status" ON "capacity_reservations" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_capacity_reservations_vat" ON "capacity_reservations" ("vat")',
)
