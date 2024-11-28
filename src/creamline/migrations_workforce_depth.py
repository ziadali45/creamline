"""Frozen migration: shift swaps, overtime, competency, timesheets.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "shift_swaps" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "requester" TEXT NOT NULL, "counterpart" TEXT NOT NULL, "shift_on" TEXT NOT NULL, "shift_label" TEXT NOT NULL, "reason" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_shift_swaps_status" ON "shift_swaps" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_shift_swaps_requester" ON "shift_swaps" ("requester")',
    'CREATE INDEX IF NOT EXISTS "idx_shift_swaps_counterpart" ON "shift_swaps" ("counterpart")',
    'CREATE TABLE IF NOT EXISTS "overtime_claims" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "staff" TEXT NOT NULL, "worked_on" TEXT NOT NULL, "minutes" INTEGER NOT NULL, "multiplier_bp" INTEGER DEFAULT 15000, "reason" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_overtime_claims_status" ON "overtime_claims" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_overtime_claims_staff" ON "overtime_claims" ("staff")',
    'CREATE TABLE IF NOT EXISTS "competencies" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "staff" TEXT NOT NULL, "skill" TEXT NOT NULL, "level" TEXT NOT NULL, "assessed_on" TEXT NOT NULL, "expires_on" TEXT NOT NULL, "assessor" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_competencies_status" ON "competencies" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_competencies_staff" ON "competencies" ("staff")',
    'CREATE TABLE IF NOT EXISTS "timesheet_entries" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "staff" TEXT NOT NULL, "work_on" TEXT NOT NULL, "starts_at" TEXT NOT NULL, "ends_at" TEXT NOT NULL, "break_minutes" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_timesheet_entries_status" ON "timesheet_entries" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_timesheet_entries_staff" ON "timesheet_entries" ("staff")',
)
