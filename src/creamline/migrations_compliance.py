"""Frozen migration: compliance: inspections, actions, certificates.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "inspections" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "inspector" TEXT NOT NULL, "authority" TEXT, "inspected_on" TEXT NOT NULL, "scope" TEXT NOT NULL, "result" TEXT NOT NULL, "next_due_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_inspections_status" ON "inspections" (status)',
    'CREATE TABLE IF NOT EXISTS "compliance_actions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "inspection" TEXT NOT NULL, "description" TEXT NOT NULL, "due_on" TEXT NOT NULL, "done_on" TEXT, "owner" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_compliance_actions_status" ON "compliance_actions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_compliance_actions_inspection" ON "compliance_actions" ("inspection")',
    'CREATE TABLE IF NOT EXISTS "certificates" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "kind" TEXT NOT NULL, "issuer" TEXT NOT NULL, "reference" TEXT, "issued_on" TEXT NOT NULL, "expires_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_certificates_status" ON "certificates" (status)',
)
