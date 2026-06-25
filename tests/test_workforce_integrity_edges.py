"""Workforce integrity edges: August full cover and July tail."""

from __future__ import annotations

from conftest import ADMIN, QA, SeedStore, section

from creamline.domain_workforce_integrity import workforce_integrity_report


def _august_workforce_scenario(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    make("staff_member", "aug-maker", name="Aug Maker", role="maker",
         started_on="2025-08-01", hourly_rate_cents=2000)  # fmt: skip
    make("training_course", "aug-vat", title="Vat operation", skill="vat_operation",
         duration_minutes=90, validity_months=12, mandatory=1)  # fmt: skip
    make("course_session", "aug-sess", course="aug-vat", session_on="2026-08-12",
         trainer="Pat", capacity=2)  # fmt: skip
    make("session_enrolment", "aug-enr", session="aug-sess", staff="aug-maker")
    move("session_enrolment", "aug-enr", "attended", actor=QA)
    move("course_session", "aug-sess", "held", actor=QA)
    make("competency", "aug-comp", staff="aug-maker", skill="vat_operation",
         level="competent", assessed_on="2026-08-13", expires_on="2027-08-13",
         assessor="Pat")  # fmt: skip
    make("absence", "aug-abs", staff="aug-maker", kind="holiday",
         starts_on="2026-08-20", ends_on="2026-08-21")  # fmt: skip
    move("absence", "aug-abs", "approved", actor=ADMIN)
    make("timesheet_entry", "aug-ts-1", staff="aug-maker", work_on="2026-08-03",
         starts_at="06:00", ends_at="14:00", break_minutes=30)  # fmt: skip
    move("timesheet_entry", "aug-ts-1", "approved", actor=ADMIN)
    make("timesheet_entry", "aug-ts-2", staff="aug-maker", work_on="2026-08-04",
         starts_at="06:00", ends_at="12:00", break_minutes=0)  # fmt: skip
    make("shift", "aug-shift-1", staff_name="Aug Maker", role="maker",
         shift_on="2026-08-03", starts_at="06:00", ends_at="14:00")  # fmt: skip
    move("shift", "aug-shift-1", "worked", actor=QA)
    make("shift", "aug-shift-2", staff_name="Aug Maker", role="maker",
         shift_on="2026-08-04", starts_at="06:00", ends_at="12:00")  # fmt: skip
    move("shift", "aug-shift-2", "worked", actor=QA)
    make("overtime_claim", "aug-ot", staff="aug-maker", worked_on="2026-08-03",
         minutes=60, multiplier_bp=15000, reason="cover")  # fmt: skip
    move("overtime_claim", "aug-ot", "approved", actor=ADMIN)
    make("assessment_attempt", "aug-att", staff="aug-maker", skill="vat_operation",
         attempted_on="2026-08-13", score_bp=9000, pass_mark_bp=7000,
         result="pass")  # fmt: skip
    make("refresher_plan", "aug-plan", staff="aug-maker", skill="vat_operation",
         due_on="2026-08-31", session="aug-sess")  # fmt: skip
    move("refresher_plan", "aug-plan", "booked", actor=ADMIN)
    move("refresher_plan", "aug-plan", "completed", actor=ADMIN)


def test_workforce_integrity_august_full_cover(seeded: SeedStore) -> None:
    _august_workforce_scenario(seeded)
    august_result = workforce_integrity_report(seeded, "2026-08")
    august_staff = section(august_result, "staff")
    assert august_staff["employed"] == 1
    assert august_staff["started_in_period"] == []
    august_timesheets = section(august_result, "timesheets")
    assert august_timesheets["paid_minutes"] == 810
    assert august_timesheets["approved_minutes"] == 450
    assert august_timesheets["entries_on_approved_absence"] == []
    august_shifts = section(august_result, "shifts")
    assert august_shifts["worked_minutes"] == 840
    assert august_shifts["timesheet_variance_minutes"] == -30
    assert august_shifts["timesheets_without_worked_shift"] == []
    august_overtime = section(august_result, "overtime")
    assert august_overtime["approved_minutes"] == 60
    assert august_overtime["approved_pay_cents"] == 3000
    assert august_overtime["claims_without_timesheet"] == []
    august_absences = section(august_result, "absences")
    assert august_absences["approved_days"] == 2
    assert august_absences["days_by_kind"] == {"holiday": 2}
    august_training = section(august_result, "training")
    assert august_training["attended"] == 1
    assert august_training["attendance_bp"] == 10_000
    assert august_training["attended_minutes"] == 90
    assert august_training["records_completed"] == 1
    august_assessments = section(august_result, "assessments")
    assert august_assessments["pass_bp"] == 10_000
    august_refreshers = section(august_result, "refreshers")
    assert august_refreshers["completion_bp"] == 10_000
    assert august_refreshers["live_overdue_at_period_end"] == []
    august_competency = section(august_result, "competency")
    assert august_competency["mandatory_covered"] == 1
    assert august_competency["mandatory_compliance_bp"] == 10_000
    assert august_competency["mandatory_gaps"] == []
    august_cycle = section(august_result, "cycle")
    assert august_cycle["conflict_codes"] == []
    august_previous = section(august_result, "previous")
    assert august_previous["period"] == "2026-07"
    assert august_previous["paid_minutes"] == 0
    assert august_previous["paid_minutes_delta"] == 810


def test_workforce_integrity_september_tail(seeded: SeedStore) -> None:
    _august_workforce_scenario(seeded)
    september_result = workforce_integrity_report(seeded, "2026-09")
    september_timesheets = section(september_result, "timesheets")
    assert september_timesheets["paid_minutes"] == 0
    september_training = section(september_result, "training")
    assert september_training["sessions"] == 0
    assert september_training["records_completed"] == 0
    september_competency = section(september_result, "competency")
    assert september_competency["mandatory_compliance_bp"] == 10_000
    september_previous = section(september_result, "previous")
    assert september_previous["period"] == "2026-08"
    assert september_previous["paid_minutes"] == 810
    assert september_previous["absence_days"] == 2
    assert september_previous["attended_enrolments"] == 1
    assert september_previous["paid_minutes_delta"] == -810
    september_gaps = section(september_result, "gaps")
    assert september_gaps["staff_satisfaction_bp"] is None
