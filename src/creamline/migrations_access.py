"""Frozen migration: actors and api tokens.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "actors" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "display_name" TEXT NOT NULL, "role" TEXT NOT NULL, "email" TEXT, "credential_hash" TEXT, "credential_set_on" TEXT, "failed_attempts" INTEGER DEFAULT 0, "locked_until" TEXT, "must_rotate" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_actors_status" ON "actors" (status)',
    'CREATE TABLE IF NOT EXISTS "api_tokens" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "owner" TEXT NOT NULL, "token_hash" TEXT NOT NULL, "scope" TEXT NOT NULL, "expires_on" TEXT, "allowance" INTEGER DEFAULT 0, "use_count" INTEGER DEFAULT 0, "last_used_on" TEXT, "purpose" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_api_tokens_status" ON "api_tokens" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_api_tokens_owner" ON "api_tokens" ("owner")',
)
