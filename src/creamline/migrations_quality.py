"""Frozen migration: quality: competition entries, sensory panels.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "competition_entries" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "competition" TEXT NOT NULL, "category" TEXT NOT NULL, "entered_on" TEXT NOT NULL, "medal" TEXT DEFAULT \'none\')',
    'CREATE INDEX IF NOT EXISTS "idx_competition_entries_status" ON "competition_entries" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_competition_entries_wheel" ON "competition_entries" ("wheel")',
    'CREATE TABLE IF NOT EXISTS "sensory_panels" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "held_on" TEXT NOT NULL, "product_name" TEXT NOT NULL, "panellists" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_sensory_panels_status" ON "sensory_panels" (status)',
    'CREATE TABLE IF NOT EXISTS "sensory_scores" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "panel" TEXT NOT NULL, "panellist" TEXT NOT NULL, "attribute" TEXT NOT NULL, "score" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_sensory_scores_status" ON "sensory_scores" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_sensory_scores_panel" ON "sensory_scores" ("panel")',
)
