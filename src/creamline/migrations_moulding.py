"""Frozen migration: moulding and brining.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "moulding_runs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "batch" TEXT NOT NULL, "moulded_on" TEXT NOT NULL, "mould_count" INTEGER NOT NULL, "wheel_weight_grams" INTEGER NOT NULL, "total_grams" INTEGER NOT NULL, "mould_type" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_moulding_runs_status" ON "moulding_runs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_moulding_runs_batch" ON "moulding_runs" ("batch")',
    'CREATE TABLE IF NOT EXISTS "press_cycles" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "run" TEXT NOT NULL, "sequence" INTEGER NOT NULL, "pressure_kpa" INTEGER NOT NULL, "minutes" INTEGER NOT NULL, "actual_minutes" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_press_cycles_status" ON "press_cycles" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_press_cycles_run" ON "press_cycles" ("run")',
    'CREATE TABLE IF NOT EXISTS "brine_batches" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "concentration_bp" INTEGER NOT NULL, "volume_ml" INTEGER NOT NULL, "made_on" TEXT NOT NULL, "reuse_count" INTEGER DEFAULT 0, "max_reuses" INTEGER DEFAULT 20)',
    'CREATE INDEX IF NOT EXISTS "idx_brine_batches_status" ON "brine_batches" (status)',
    'CREATE TABLE IF NOT EXISTS "brine_immersions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "brine" TEXT NOT NULL, "run" TEXT NOT NULL, "wheel_count" INTEGER NOT NULL, "immersed_on" TEXT NOT NULL, "planned_hours" INTEGER NOT NULL, "removed_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_brine_immersions_status" ON "brine_immersions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_brine_immersions_brine" ON "brine_immersions" ("brine")',
    'CREATE INDEX IF NOT EXISTS "idx_brine_immersions_run" ON "brine_immersions" ("run")',
)
