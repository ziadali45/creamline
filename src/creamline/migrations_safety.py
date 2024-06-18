"""Frozen migration: food safety and traceability.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "lab_samples" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "source_type" TEXT NOT NULL, "source_code" TEXT NOT NULL, "sampled_on" TEXT NOT NULL, "sampler" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_lab_samples_status" ON "lab_samples" (status)',
    'CREATE TABLE IF NOT EXISTS "lab_results" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "sample" TEXT NOT NULL, "analyte" TEXT NOT NULL, "result_value" INTEGER NOT NULL, "limit_value" INTEGER NOT NULL, "unit" TEXT, "passed" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_lab_results_status" ON "lab_results" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_lab_results_sample" ON "lab_results" ("sample")',
    'CREATE TABLE IF NOT EXISTS "haccp_checks" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "checkpoint" TEXT NOT NULL, "area" TEXT NOT NULL, "due_on" TEXT NOT NULL, "interval_days" INTEGER DEFAULT 0, "result" TEXT DEFAULT \'pending\', "checked_on" TEXT, "corrective_action" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_haccp_checks_status" ON "haccp_checks" (status)',
    'CREATE TABLE IF NOT EXISTS "recall_cases" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "lot" TEXT NOT NULL, "opened_on" TEXT NOT NULL, "reason" TEXT NOT NULL, "severity" TEXT DEFAULT \'medium\')',
    'CREATE INDEX IF NOT EXISTS "idx_recall_cases_status" ON "recall_cases" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_recall_cases_lot" ON "recall_cases" ("lot")',
    'CREATE TABLE IF NOT EXISTS "trace_links" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "from_type" TEXT NOT NULL, "from_code" TEXT NOT NULL, "to_type" TEXT NOT NULL, "to_code" TEXT NOT NULL, "relation" TEXT NOT NULL, "linked_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_trace_links_status" ON "trace_links" (status)',
)
