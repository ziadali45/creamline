"""Frozen migration: environment: waste streams, collections, effluent.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "waste_streams" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "destination" TEXT NOT NULL, "contractor" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_waste_streams_status" ON "waste_streams" (status)',
    'CREATE TABLE IF NOT EXISTS "waste_collections" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "stream" TEXT NOT NULL, "collected_on" TEXT NOT NULL, "weight_grams" INTEGER NOT NULL, "cost_cents" INTEGER DEFAULT 0, "transfer_note" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_waste_collections_status" ON "waste_collections" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_waste_collections_stream" ON "waste_collections" ("stream")',
    'CREATE TABLE IF NOT EXISTS "effluent_samples" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "sampled_on" TEXT NOT NULL, "discharge_ml" INTEGER NOT NULL, "bod_mg_per_litre" INTEGER, "cod_mg_per_litre" INTEGER, "ph_centi" INTEGER, "corrective_action" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_effluent_samples_status" ON "effluent_samples" (status)',
)
