"""Frozen migration: export packs, lines, pallets, inspections, indicators.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "export_packs" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "consignment" TEXT NOT NULL, "pack_number" TEXT NOT NULL, "packed_on" TEXT NOT NULL, "gross_grams" INTEGER NOT NULL, "tare_grams" INTEGER NOT NULL, "net_grams" INTEGER NOT NULL, "seal_number" TEXT, "pallet" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_export_packs_status" ON "export_packs" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_export_packs_consignment" ON "export_packs" ("consignment")',
    'CREATE INDEX IF NOT EXISTS "idx_export_packs_pallet" ON "export_packs" ("pallet")',
    'CREATE TABLE IF NOT EXISTS "pack_lines" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "pack" TEXT NOT NULL, "finished_lot" TEXT NOT NULL, "units" INTEGER NOT NULL, "unit_weight_grams" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_pack_lines_status" ON "pack_lines" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_pack_lines_pack" ON "pack_lines" ("pack")',
    'CREATE INDEX IF NOT EXISTS "idx_pack_lines_finished_lot" ON "pack_lines" ("finished_lot")',
    'CREATE TABLE IF NOT EXISTS "export_pallets" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "consignment" TEXT NOT NULL, "position" INTEGER NOT NULL, "stacked_on" TEXT NOT NULL, "max_load_grams" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_export_pallets_status" ON "export_pallets" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_export_pallets_consignment" ON "export_pallets" ("consignment")',
    'CREATE TABLE IF NOT EXISTS "pack_inspections" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "pack" TEXT NOT NULL, "inspected_on" TEXT NOT NULL, "inspector" TEXT NOT NULL, "result" TEXT NOT NULL, "defect_count" INTEGER DEFAULT 0, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_pack_inspections_status" ON "pack_inspections" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_pack_inspections_pack" ON "pack_inspections" ("pack")',
    'CREATE TABLE IF NOT EXISTS "temperature_indicators" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "pack" TEXT NOT NULL, "indicator_type" TEXT NOT NULL, "threshold_mdeg" INTEGER NOT NULL, "triggered" INTEGER DEFAULT 0, "read_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_temperature_indicators_status" ON "temperature_indicators" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_temperature_indicators_pack" ON "temperature_indicators" ("pack")',
)
