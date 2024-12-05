"""Frozen migration: private events, feedback, freight, customs.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "private_events" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "host_name" TEXT NOT NULL, "event_on" TEXT NOT NULL, "starts_at" TEXT NOT NULL, "ends_at" TEXT NOT NULL, "venue" TEXT NOT NULL, "guests" INTEGER NOT NULL, "hire_fee_cents" INTEGER NOT NULL, "deposit_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_private_events_status" ON "private_events" (status)',
    'CREATE TABLE IF NOT EXISTS "visitor_feedbacks" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "visit_on" TEXT NOT NULL, "source" TEXT NOT NULL, "rating" INTEGER NOT NULL, "would_return" INTEGER DEFAULT 0, "comment" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_visitor_feedbacks_status" ON "visitor_feedbacks" (status)',
    'CREATE TABLE IF NOT EXISTS "freight_bookings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "consignment" TEXT NOT NULL, "carrier" TEXT NOT NULL, "mode" TEXT NOT NULL, "booked_on" TEXT NOT NULL, "departs_on" TEXT NOT NULL, "arrives_on" TEXT, "freight_cost_cents" INTEGER NOT NULL, "insurance_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_freight_bookings_status" ON "freight_bookings" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_freight_bookings_consignment" ON "freight_bookings" ("consignment")',
    'CREATE TABLE IF NOT EXISTS "customs_declarations" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "consignment" TEXT NOT NULL, "declaration_number" TEXT NOT NULL UNIQUE, "declared_on" TEXT NOT NULL, "customs_value_cents" INTEGER NOT NULL, "duty_bp" INTEGER DEFAULT 0, "duty_paid_cents" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_customs_declarations_status" ON "customs_declarations" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_customs_declarations_consignment" ON "customs_declarations" ("consignment")',
)
