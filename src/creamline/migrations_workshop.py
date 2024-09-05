"""Frozen migration: workshop: spare parts and work orders.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "spare_parts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "name" TEXT NOT NULL, "equipment" TEXT, "stock_count" INTEGER DEFAULT 0, "reorder_level" INTEGER DEFAULT 0, "unit_cost_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_spare_parts_status" ON "spare_parts" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_spare_parts_equipment" ON "spare_parts" ("equipment")',
    'CREATE TABLE IF NOT EXISTS "work_orders" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "equipment" TEXT NOT NULL, "title" TEXT NOT NULL, "priority" TEXT DEFAULT \'normal\', "opened_on" TEXT NOT NULL, "due_on" TEXT, "completed_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_work_orders_status" ON "work_orders" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_work_orders_equipment" ON "work_orders" ("equipment")',
    'CREATE TABLE IF NOT EXISTS "part_issues" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "work_order" TEXT NOT NULL, "part" TEXT NOT NULL, "units" INTEGER NOT NULL, "issued_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_part_issues_status" ON "part_issues" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_part_issues_work_order" ON "part_issues" ("work_order")',
    'CREATE INDEX IF NOT EXISTS "idx_part_issues_part" ON "part_issues" ("part")',
)
