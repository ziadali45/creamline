"""Frozen migration: retail: gift cards.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "gift_cards" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "initial_cents" INTEGER NOT NULL, "balance_cents" INTEGER DEFAULT 0, "sold_on" TEXT NOT NULL, "expires_on" TEXT, "purchaser" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_gift_cards_status" ON "gift_cards" (status)',
    'CREATE TABLE IF NOT EXISTS "gift_card_redemptions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "card" TEXT NOT NULL, "redeemed_on" TEXT NOT NULL, "amount_cents" INTEGER NOT NULL, "till_reference" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_gift_card_redemptions_status" ON "gift_card_redemptions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_gift_card_redemptions_card" ON "gift_card_redemptions" ("card")',
)
