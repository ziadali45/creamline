"""Frozen migration: box lines, waves, assignments, preferences, churn surveys.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "box_content_lines" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "box" TEXT NOT NULL, "product_name" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_weight_grams" INTEGER NOT NULL, "lot" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_box_content_lines_status" ON "box_content_lines" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_box_content_lines_box" ON "box_content_lines" ("box")',
    'CREATE INDEX IF NOT EXISTS "idx_box_content_lines_lot" ON "box_content_lines" ("lot")',
    'CREATE TABLE IF NOT EXISTS "fulfilment_waves" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wave_on" TEXT NOT NULL, "capacity_boxes" INTEGER NOT NULL, "planned_boxes" INTEGER NOT NULL, "packed_boxes" INTEGER DEFAULT 0, "carrier" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_fulfilment_waves_status" ON "fulfilment_waves" (status)',
    'CREATE TABLE IF NOT EXISTS "wave_assignments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "wave" TEXT NOT NULL, "subscription" TEXT NOT NULL, "box" TEXT, "sequence" INTEGER NOT NULL, "hold_reason" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_wave_assignments_status" ON "wave_assignments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_wave_assignments_wave" ON "wave_assignments" ("wave")',
    'CREATE INDEX IF NOT EXISTS "idx_wave_assignments_subscription" ON "wave_assignments" ("subscription")',
    'CREATE INDEX IF NOT EXISTS "idx_wave_assignments_box" ON "wave_assignments" ("box")',
    'CREATE TABLE IF NOT EXISTS "member_preferences" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "subscription" TEXT NOT NULL, "preference_type" TEXT NOT NULL, "note" TEXT, "recorded_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_member_preferences_status" ON "member_preferences" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_member_preferences_subscription" ON "member_preferences" ("subscription")',
    'CREATE TABLE IF NOT EXISTS "churn_surveys" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "subscription" TEXT NOT NULL, "surveyed_on" TEXT NOT NULL, "reason" TEXT NOT NULL, "satisfaction_score" INTEGER NOT NULL, "would_return" INTEGER DEFAULT 0, "comment" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_churn_surveys_status" ON "churn_surveys" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_churn_surveys_subscription" ON "churn_surveys" ("subscription")',
)
