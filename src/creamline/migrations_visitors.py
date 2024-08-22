"""Frozen migration: visitors: tours, tastings, export consignments.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "tour_bookings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "visitor_name" TEXT NOT NULL, "contact_email" TEXT, "tour_on" TEXT NOT NULL, "starts_at" TEXT NOT NULL, "party_size" INTEGER NOT NULL, "price_cents_per_person" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_tour_bookings_status" ON "tour_bookings" (status)',
    'CREATE TABLE IF NOT EXISTS "tasting_sessions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "session_on" TEXT NOT NULL, "host" TEXT NOT NULL, "theme" TEXT NOT NULL, "seats" INTEGER NOT NULL, "booked_seats" INTEGER DEFAULT 0, "price_cents_per_seat" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_tasting_sessions_status" ON "tasting_sessions" (status)',
    'CREATE TABLE IF NOT EXISTS "tasting_bookings" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "session" TEXT NOT NULL, "visitor_name" TEXT NOT NULL, "seats" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_tasting_bookings_status" ON "tasting_bookings" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_tasting_bookings_session" ON "tasting_bookings" ("session")',
    'CREATE TABLE IF NOT EXISTS "export_consignments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "customer" TEXT NOT NULL, "destination_country" TEXT NOT NULL, "shipped_on" TEXT, "carrier" TEXT, "customs_reference" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_export_consignments_status" ON "export_consignments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_export_consignments_customer" ON "export_consignments" ("customer")',
    'CREATE TABLE IF NOT EXISTS "export_documents" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "consignment" TEXT NOT NULL, "kind" TEXT NOT NULL, "reference" TEXT NOT NULL, "issued_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_export_documents_status" ON "export_documents" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_export_documents_consignment" ON "export_documents" ("consignment")',
)
