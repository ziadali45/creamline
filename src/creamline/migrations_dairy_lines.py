"""Frozen migration: separator runs, packing runs, skim dispositions.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "separator_runs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "silo" TEXT NOT NULL, "run_on" TEXT NOT NULL, "input_ml" INTEGER NOT NULL, "cream_ml" INTEGER NOT NULL, "skim_ml" INTEGER NOT NULL, "sludge_ml" INTEGER DEFAULT 0, "fat_in_bp" INTEGER NOT NULL, "fat_cream_bp" INTEGER NOT NULL, "fat_skim_bp" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_separator_runs_status" ON "separator_runs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_separator_runs_silo" ON "separator_runs" ("silo")',
    'CREATE TABLE IF NOT EXISTS "butter_packing_runs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "churn" TEXT NOT NULL, "packed_on" TEXT NOT NULL, "pack_size_grams" INTEGER NOT NULL, "packs" INTEGER NOT NULL, "waste_grams" INTEGER DEFAULT 0, "line" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_butter_packing_runs_status" ON "butter_packing_runs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_butter_packing_runs_churn" ON "butter_packing_runs" ("churn")',
    'CREATE TABLE IF NOT EXISTS "yoghurt_packing_runs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "batch" TEXT NOT NULL, "packed_on" TEXT NOT NULL, "pot_ml" INTEGER NOT NULL, "pots" INTEGER NOT NULL, "waste_ml" INTEGER DEFAULT 0, "flavour" TEXT NOT NULL DEFAULT \'plain\')',
    'CREATE INDEX IF NOT EXISTS "idx_yoghurt_packing_runs_status" ON "yoghurt_packing_runs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_yoghurt_packing_runs_batch" ON "yoghurt_packing_runs" ("batch")',
    'CREATE TABLE IF NOT EXISTS "skim_dispositions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "separator_run" TEXT NOT NULL, "disposition" TEXT NOT NULL, "volume_ml" INTEGER NOT NULL, "dispatched_on" TEXT NOT NULL, "destination" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_skim_dispositions_status" ON "skim_dispositions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_skim_dispositions_separator_run" ON "skim_dispositions" ("separator_run")',
)
