"""Frozen migration: tour guides, assignments, incidents, season passes.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "tour_guides" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "languages" TEXT NOT NULL, "max_group_size" INTEGER NOT NULL, "hourly_rate_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_tour_guides_status" ON "tour_guides" (status)',
    'CREATE TABLE IF NOT EXISTS "guide_assignments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "guide" TEXT NOT NULL, "tour_on" TEXT NOT NULL, "starts_at" TEXT NOT NULL, "party_size" INTEGER NOT NULL, "language" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_guide_assignments_status" ON "guide_assignments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_guide_assignments_guide" ON "guide_assignments" ("guide")',
    'CREATE TABLE IF NOT EXISTS "visitor_incidents" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "occurred_on" TEXT NOT NULL, "location" TEXT NOT NULL, "kind" TEXT NOT NULL, "severity" TEXT NOT NULL, "description" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_visitor_incidents_status" ON "visitor_incidents" (status)',
    'CREATE TABLE IF NOT EXISTS "season_passes" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "holder_name" TEXT NOT NULL, "valid_from" TEXT NOT NULL, "valid_to" TEXT NOT NULL, "visits_allowed" INTEGER NOT NULL, "visits_used" INTEGER DEFAULT 0, "price_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_season_passes_status" ON "season_passes" (status)',
    'CREATE TABLE IF NOT EXISTS "pass_visits" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "season_pass" TEXT NOT NULL, "visited_on" TEXT NOT NULL, "party_size" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_pass_visits_status" ON "pass_visits" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_pass_visits_season_pass" ON "pass_visits" ("season_pass")',
)
