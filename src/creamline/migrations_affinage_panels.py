"""Frozen migration: wheel reservations, affinage plans, cave excursions, grading panels.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "wheel_reservations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wheel" TEXT NOT NULL, "customer_name" TEXT NOT NULL, "reserved_on" TEXT NOT NULL, "collect_by" TEXT NOT NULL, "deposit_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_reservations_status" ON "wheel_reservations" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_wheel_reservations_wheel" ON "wheel_reservations" ("wheel")',
    'CREATE TABLE IF NOT EXISTS "affinage_plans" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "style" TEXT NOT NULL, "target_age_days" INTEGER NOT NULL, "turn_interval_days" INTEGER NOT NULL, "wash_interval_days" INTEGER DEFAULT 0, "target_temp_mdeg" INTEGER NOT NULL, "target_humidity_bp" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_affinage_plans_status" ON "affinage_plans" (status)',
    'CREATE TABLE IF NOT EXISTS "cave_excursions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "room" TEXT NOT NULL, "started_on" TEXT NOT NULL, "ended_on" TEXT NOT NULL, "peak_temp_mdeg" INTEGER NOT NULL, "cause" TEXT NOT NULL, "wheels_affected" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_cave_excursions_status" ON "cave_excursions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_cave_excursions_room" ON "cave_excursions" ("room")',
    'CREATE TABLE IF NOT EXISTS "grading_panels" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "panel_on" TEXT NOT NULL, "chair" TEXT NOT NULL, "member_count" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_grading_panels_status" ON "grading_panels" (status)',
    'CREATE TABLE IF NOT EXISTS "panel_scores" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "panel" TEXT NOT NULL, "wheel" TEXT NOT NULL, "scorer" TEXT NOT NULL, "appearance_score" INTEGER NOT NULL, "texture_score" INTEGER NOT NULL, "flavour_score" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_panel_scores_status" ON "panel_scores" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_panel_scores_panel" ON "panel_scores" ("panel")',
    'CREATE INDEX IF NOT EXISTS "idx_panel_scores_wheel" ON "panel_scores" ("wheel")',
)
