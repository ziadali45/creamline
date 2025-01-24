"""Frozen migration: critical limits, monitoring, incidents, exercises, notifications.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "critical_limits" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "checkpoint" TEXT NOT NULL, "parameter" TEXT NOT NULL, "minimum_value" INTEGER NOT NULL, "maximum_value" INTEGER NOT NULL, "unit" TEXT NOT NULL, "monitoring_interval_minutes" INTEGER NOT NULL, "corrective_procedure" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_critical_limits_status" ON "critical_limits" (status)',
    'CREATE TABLE IF NOT EXISTS "monitoring_records" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "limit" TEXT NOT NULL, "recorded_on" TEXT NOT NULL, "recorded_at" TEXT NOT NULL, "measured_value" INTEGER NOT NULL, "within_limit" INTEGER DEFAULT 0, "operator" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_monitoring_records_status" ON "monitoring_records" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_monitoring_records_limit" ON "monitoring_records" ("limit")',
    'CREATE TABLE IF NOT EXISTS "deviation_incidents" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "monitoring" TEXT NOT NULL, "detected_on" TEXT NOT NULL, "severity" TEXT NOT NULL, "product_held_grams" INTEGER DEFAULT 0, "disposition" TEXT DEFAULT \'rework\', "root_cause" TEXT, "closed_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_deviation_incidents_status" ON "deviation_incidents" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_deviation_incidents_monitoring" ON "deviation_incidents" ("monitoring")',
    'CREATE TABLE IF NOT EXISTS "recall_exercises" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "scenario" TEXT NOT NULL, "exercised_on" TEXT NOT NULL, "target_minutes" INTEGER NOT NULL, "traced_minutes" INTEGER DEFAULT 0, "lots_total" INTEGER NOT NULL, "lots_traced" INTEGER DEFAULT 0, "customers_total" INTEGER DEFAULT 0, "customers_reached" INTEGER DEFAULT 0, "gaps_found" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_recall_exercises_status" ON "recall_exercises" (status)',
    'CREATE TABLE IF NOT EXISTS "customer_notifications" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "recall" TEXT NOT NULL, "customer" TEXT NOT NULL, "notified_on" TEXT NOT NULL, "channel" TEXT NOT NULL, "acknowledged_on" TEXT, "response" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_customer_notifications_status" ON "customer_notifications" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_customer_notifications_recall" ON "customer_notifications" ("recall")',
    'CREATE INDEX IF NOT EXISTS "idx_customer_notifications_customer" ON "customer_notifications" ("customer")',
)
