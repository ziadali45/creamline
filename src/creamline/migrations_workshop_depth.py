"""Frozen migration: inspections, tool loans, part receipts.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "equipment_inspections" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "inspected_on" TEXT NOT NULL, "next_due_on" TEXT NOT NULL, "checklist" TEXT NOT NULL, "result" TEXT NOT NULL, "defect_count" INTEGER DEFAULT 0, "notes" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_equipment_inspections_status" ON "equipment_inspections" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_equipment_inspections_equipment" ON "equipment_inspections" ("equipment")',
    'CREATE TABLE IF NOT EXISTS "tool_loans" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "tool_name" TEXT NOT NULL, "borrower" TEXT NOT NULL, "loaned_on" TEXT NOT NULL, "due_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_tool_loans_status" ON "tool_loans" (status)',
    'CREATE TABLE IF NOT EXISTS "part_receipts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "part" TEXT NOT NULL, "units" INTEGER NOT NULL, "received_on" TEXT NOT NULL, "unit_cost_cents" INTEGER DEFAULT 0, "supplier_name" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_part_receipts_status" ON "part_receipts" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_part_receipts_part" ON "part_receipts" ("part")',
)
