"""Frozen migration: recipes: formulations and ingredients.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "cheese_recipes" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "style" TEXT NOT NULL, "target_yield_bp" INTEGER NOT NULL, "min_age_days" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_cheese_recipes_status" ON "cheese_recipes" (status)',
    'CREATE TABLE IF NOT EXISTS "recipe_ingredients" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "recipe" TEXT NOT NULL, "ingredient" TEXT NOT NULL, "grams_per_100l" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_recipe_ingredients_status" ON "recipe_ingredients" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_recipe_ingredients_recipe" ON "recipe_ingredients" ("recipe")',
)
