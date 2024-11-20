"""Frozen migration: subscription pauses, credits, substitutions, gifts.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "subscription_pauses" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "subscription" TEXT NOT NULL, "starts_on" TEXT NOT NULL, "ends_on" TEXT, "reason" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_subscription_pauses_status" ON "subscription_pauses" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_subscription_pauses_subscription" ON "subscription_pauses" ("subscription")',
    'CREATE TABLE IF NOT EXISTS "subscription_credits" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "subscription" TEXT NOT NULL, "issued_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "reason" TEXT NOT NULL, "expires_on" TEXT NOT NULL, "redeemed_on" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_subscription_credits_status" ON "subscription_credits" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_subscription_credits_subscription" ON "subscription_credits" ("subscription")',
    'CREATE TABLE IF NOT EXISTS "box_substitutions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "box" TEXT NOT NULL, "original_product" TEXT NOT NULL, "substitute_product" TEXT NOT NULL, "reason" TEXT NOT NULL, "units" INTEGER NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_box_substitutions_status" ON "box_substitutions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_box_substitutions_box" ON "box_substitutions" ("box")',
    'CREATE TABLE IF NOT EXISTS "gift_subscriptions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "plan" TEXT NOT NULL, "giver_name" TEXT NOT NULL, "recipient_name" TEXT NOT NULL, "starts_on" TEXT NOT NULL, "expires_on" TEXT NOT NULL, "boxes_total" INTEGER NOT NULL, "boxes_claimed" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_gift_subscriptions_status" ON "gift_subscriptions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_gift_subscriptions_plan" ON "gift_subscriptions" ("plan")',
)
