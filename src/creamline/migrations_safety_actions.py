"""Frozen migration: corrective actions, recall drills, allergen changeovers, pest visits.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "corrective_actions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "source_type" TEXT NOT NULL, "source_code" TEXT NOT NULL, "description" TEXT NOT NULL, "owner" TEXT NOT NULL, "severity" TEXT NOT NULL DEFAULT \'major\', "opened_on" TEXT NOT NULL, "due_on" TEXT NOT NULL, "completed_on" TEXT, "verified_by" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_corrective_actions_status" ON "corrective_actions" (status)',
    'CREATE TABLE IF NOT EXISTS "recall_drills" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "scenario" TEXT NOT NULL, "started_on" TEXT NOT NULL, "target_minutes" INTEGER NOT NULL, "actual_minutes" INTEGER DEFAULT 0, "lots_in_scope" INTEGER NOT NULL, "lots_traced" INTEGER DEFAULT 0, "customers_total" INTEGER DEFAULT 0, "customers_contacted" INTEGER DEFAULT 0, "lessons" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_recall_drills_status" ON "recall_drills" (status)',
    'CREATE TABLE IF NOT EXISTS "allergen_changeovers" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "from_product" TEXT NOT NULL, "to_product" TEXT NOT NULL, "allergen" TEXT NOT NULL, "cleaned_on" TEXT NOT NULL, "method" TEXT NOT NULL, "verified_by" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_allergen_changeovers_status" ON "allergen_changeovers" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_allergen_changeovers_equipment" ON "allergen_changeovers" ("equipment")',
    'CREATE TABLE IF NOT EXISTS "pest_control_visits" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "area" TEXT NOT NULL, "visited_on" TEXT NOT NULL, "provider" TEXT, "bait_stations_total" INTEGER NOT NULL, "bait_stations_checked" INTEGER NOT NULL, "findings" INTEGER DEFAULT 0, "next_due_on" TEXT NOT NULL, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_pest_control_visits_status" ON "pest_control_visits" (status)',
)
