"""Frozen migration: supply agreements, milestones, vendor audits, tenders, bids.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "supply_agreements" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vendor" TEXT NOT NULL, "title" TEXT NOT NULL, "starts_on" TEXT NOT NULL, "ends_on" TEXT NOT NULL, "notice_days" INTEGER DEFAULT 30, "rebate_bp" INTEGER DEFAULT 0, "minimum_spend_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_supply_agreements_status" ON "supply_agreements" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_supply_agreements_vendor" ON "supply_agreements" ("vendor")',
    'CREATE TABLE IF NOT EXISTS "agreement_milestones" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "agreement" TEXT NOT NULL, "due_on" TEXT NOT NULL, "description" TEXT NOT NULL, "amount_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_agreement_milestones_status" ON "agreement_milestones" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_agreement_milestones_agreement" ON "agreement_milestones" ("agreement")',
    'CREATE TABLE IF NOT EXISTS "vendor_audits" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "vendor" TEXT NOT NULL, "audited_on" TEXT NOT NULL, "auditor" TEXT NOT NULL, "score_bp" INTEGER NOT NULL, "findings_count" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_vendor_audits_status" ON "vendor_audits" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_vendor_audits_vendor" ON "vendor_audits" ("vendor")',
    'CREATE TABLE IF NOT EXISTS "tenders" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "item" TEXT NOT NULL, "issued_on" TEXT NOT NULL, "closes_on" TEXT NOT NULL, "estimated_units" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_tenders_status" ON "tenders" (status)',
    'CREATE TABLE IF NOT EXISTS "tender_bids" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "tender" TEXT NOT NULL, "vendor" TEXT NOT NULL, "unit_price_cents" INTEGER NOT NULL, "lead_days" INTEGER DEFAULT 0, "submitted_on" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_tender_bids_status" ON "tender_bids" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_tender_bids_tender" ON "tender_bids" ("tender")',
    'CREATE INDEX IF NOT EXISTS "idx_tender_bids_vendor" ON "tender_bids" ("vendor")',
)
