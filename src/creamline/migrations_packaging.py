"""Frozen migration: packaging and finished lots.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "packaging_runs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "product_name" TEXT NOT NULL, "wheel" TEXT, "cut" TEXT, "packed_on" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_weight_grams" INTEGER NOT NULL, "shelf_life_days" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_packaging_runs_status" ON "packaging_runs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_packaging_runs_wheel" ON "packaging_runs" ("wheel")',
    'CREATE INDEX IF NOT EXISTS "idx_packaging_runs_cut" ON "packaging_runs" ("cut")',
    'CREATE TABLE IF NOT EXISTS "label_batches" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "run" TEXT NOT NULL, "label_count" INTEGER NOT NULL, "printed_on" TEXT NOT NULL, "template" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_label_batches_status" ON "label_batches" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_label_batches_run" ON "label_batches" ("run")',
    'CREATE TABLE IF NOT EXISTS "finished_lots" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "run" TEXT NOT NULL, "product_name" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_weight_grams" INTEGER NOT NULL, "packed_on" TEXT NOT NULL, "expires_on" TEXT NOT NULL, "unit_price_cents" INTEGER NOT NULL, "channel" TEXT DEFAULT \'wholesale\')',
    'CREATE INDEX IF NOT EXISTS "idx_finished_lots_status" ON "finished_lots" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_finished_lots_run" ON "finished_lots" ("run")',
    'CREATE TABLE IF NOT EXISTS "pallets" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "lot" TEXT NOT NULL, "location" TEXT NOT NULL, "units" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_pallets_status" ON "pallets" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_pallets_lot" ON "pallets" ("lot")',
)
