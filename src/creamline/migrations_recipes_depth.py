"""Frozen migration: trials, substitutions, parameters, costings, changes.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "recipe_trials" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "recipe" TEXT NOT NULL, "trial_on" TEXT NOT NULL, "milk_ml" INTEGER NOT NULL, "actual_yield_bp" INTEGER NOT NULL, "sensory_score" INTEGER DEFAULT 0, "outcome" TEXT NOT NULL, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_recipe_trials_status" ON "recipe_trials" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_recipe_trials_recipe" ON "recipe_trials" ("recipe")',
    'CREATE TABLE IF NOT EXISTS "ingredient_substitutions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "recipe" TEXT NOT NULL, "original" TEXT NOT NULL, "substitute" TEXT NOT NULL, "ratio_bp" INTEGER NOT NULL, "reason" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_ingredient_substitutions_status" ON "ingredient_substitutions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_ingredient_substitutions_recipe" ON "ingredient_substitutions" ("recipe")',
    'CREATE TABLE IF NOT EXISTS "make_parameters" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "recipe" TEXT NOT NULL, "parameter" TEXT NOT NULL, "target_value" INTEGER NOT NULL, "minimum_value" INTEGER NOT NULL, "maximum_value" INTEGER NOT NULL, "unit" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_make_parameters_status" ON "make_parameters" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_make_parameters_recipe" ON "make_parameters" ("recipe")',
    'CREATE TABLE IF NOT EXISTS "recipe_costings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "recipe" TEXT NOT NULL, "costed_on" TEXT NOT NULL, "milk_cost_cents_per_100l" INTEGER NOT NULL, "ingredient_cost_cents_per_100l" INTEGER DEFAULT 0, "labour_cost_cents_per_100l" INTEGER DEFAULT 0, "packaging_cost_cents_per_100l" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_recipe_costings_status" ON "recipe_costings" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_recipe_costings_recipe" ON "recipe_costings" ("recipe")',
    'CREATE TABLE IF NOT EXISTS "recipe_change_requests" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "recipe" TEXT NOT NULL, "requested_on" TEXT NOT NULL, "change_summary" TEXT NOT NULL, "rationale" TEXT NOT NULL, "risk" TEXT DEFAULT \'medium\')',
    'CREATE INDEX IF NOT EXISTS "idx_recipe_change_requests_status" ON "recipe_change_requests" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_recipe_change_requests_recipe" ON "recipe_change_requests" ("recipe")',
)
