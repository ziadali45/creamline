"""Frozen migration: courses, sessions, enrolments, assessments, refreshers.

Literal DDL generated from the declarations at authoring time.
Never edit after landing: the recorded checksum refuses a
changed text. New schema arrives as a new migration.
"""

STATEMENTS: tuple[str, ...] = (
    'CREATE TABLE IF NOT EXISTS "training_courses" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "title" TEXT NOT NULL, "skill" TEXT NOT NULL, "duration_minutes" INTEGER NOT NULL, "validity_months" INTEGER NOT NULL, "mandatory" INTEGER DEFAULT 0)',
    'CREATE INDEX IF NOT EXISTS "idx_training_courses_status" ON "training_courses" (status)',
    'CREATE TABLE IF NOT EXISTS "course_sessions" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "course" TEXT NOT NULL, "session_on" TEXT NOT NULL, "trainer" TEXT NOT NULL, "capacity" INTEGER NOT NULL, "location" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_course_sessions_status" ON "course_sessions" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_course_sessions_course" ON "course_sessions" ("course")',
    'CREATE TABLE IF NOT EXISTS "session_enrolments" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "session" TEXT NOT NULL, "staff" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_session_enrolments_status" ON "session_enrolments" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_session_enrolments_session" ON "session_enrolments" ("session")',
    'CREATE INDEX IF NOT EXISTS "idx_session_enrolments_staff" ON "session_enrolments" ("staff")',
    'CREATE TABLE IF NOT EXISTS "assessment_attempts" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "staff" TEXT NOT NULL, "skill" TEXT NOT NULL, "attempted_on" TEXT NOT NULL, "score_bp" INTEGER NOT NULL, "pass_mark_bp" INTEGER DEFAULT 7000, "result" TEXT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS "idx_assessment_attempts_status" ON "assessment_attempts" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_assessment_attempts_staff" ON "assessment_attempts" ("staff")',
    'CREATE TABLE IF NOT EXISTS "refresher_plans" (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, status TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, created_by TEXT NOT NULL, "staff" TEXT NOT NULL, "skill" TEXT NOT NULL, "due_on" TEXT NOT NULL, "session" TEXT)',
    'CREATE INDEX IF NOT EXISTS "idx_refresher_plans_status" ON "refresher_plans" (status)',
    'CREATE INDEX IF NOT EXISTS "idx_refresher_plans_staff" ON "refresher_plans" ("staff")',
    'CREATE INDEX IF NOT EXISTS "idx_refresher_plans_session" ON "refresher_plans" ("session")',
)
