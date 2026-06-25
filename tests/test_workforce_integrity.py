"""Workforce integrity: hours, absence, overtime, training."""

from __future__ import annotations

from conftest import ADMIN, QA, Cli, SeedStore, section

from creamline.domain_workforce_integrity import workforce_integrity_report


def _workforce_scenario(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    staff = (
        ("mia", "Mia Maker", "maker", "2024-01-01", 2000, "active"),
        ("tom", "Tom Packer", "packer", "2025-06-01", 1600, "active"),
        ("ada", "Ada QA", "qa", "2023-01-01", 2200, "on_leave"),
        ("sam", "Sam Driver", "driver", "2026-06-01", 1800, "active"),
        ("lee", "Lee Cleaner", "cleaner", "2022-01-01", 1400, "left"),
    )
    for code, name, role, started, rate, status in staff:
        make("staff_member", code, name=name, role=role, started_on=started,
             hourly_rate_cents=rate)  # fmt: skip
        if status != "active":
            move("staff_member", code, status, actor=ADMIN)
    make("training_course", "course-vat", title="Vat operation", skill="vat_operation",
         duration_minutes=120, validity_months=12, mandatory=1)  # fmt: skip
    make("training_course", "course-fork", title="Forklift", skill="forklift",
         duration_minutes=180, validity_months=24, mandatory=1)  # fmt: skip
    make("training_course", "course-lab", title="Lab testing", skill="lab_testing",
         duration_minutes=90, validity_months=6)  # fmt: skip
    move("training_course", "course-lab", "retired", actor=ADMIN)
    make("training_course", "course-clean", title="Cleaning validation",
         skill="cleaning_validation", duration_minutes=60, validity_months=12)  # fmt: skip
    make("course_session", "sess-may", course="course-vat", session_on="2026-05-20",
         trainer="Pat", capacity=2)  # fmt: skip
    make("session_enrolment", "enr-may-mia", session="sess-may", staff="mia")
    move("session_enrolment", "enr-may-mia", "attended", actor=QA)
    move("course_session", "sess-may", "held", actor=QA)
    make("course_session", "sess-vat", course="course-vat", session_on="2026-06-10",
         trainer="Pat", capacity=2)  # fmt: skip
    make("session_enrolment", "enr-vat-sam", session="sess-vat", staff="sam")
    move("session_enrolment", "enr-vat-sam", "no_show", actor=QA)
    make("session_enrolment", "enr-vat-mia", session="sess-vat", staff="mia")
    move("session_enrolment", "enr-vat-mia", "attended", actor=QA)
    make("session_enrolment", "enr-vat-tom", session="sess-vat", staff="tom")
    move("session_enrolment", "enr-vat-tom", "attended", actor=QA)
    move("course_session", "sess-vat", "held", actor=QA)
    make("course_session", "sess-fork", course="course-fork", session_on="2026-06-17",
         trainer="Jo", capacity=3)  # fmt: skip
    make("session_enrolment", "enr-fork-tom", session="sess-fork", staff="tom")
    make("session_enrolment", "enr-fork-sam", session="sess-fork", staff="sam")
    move("session_enrolment", "enr-fork-sam", "cancelled", actor=QA)
    make("session_enrolment", "enr-fork-ada", session="sess-fork", staff="ada")
    make("course_session", "sess-clean", course="course-clean", session_on="2026-06-24",
         trainer="Jo", capacity=1)  # fmt: skip
    make("session_enrolment", "enr-clean-mia", session="sess-clean", staff="mia")
    move("session_enrolment", "enr-clean-mia", "cancelled", actor=QA)
    move("course_session", "sess-clean", "cancelled", actor=QA)
    make("training_record", "rec-ada-lab", staff="ada", course="Lab testing",
         completed_on="2026-06-12", expires_on="2026-12-12", provider="LabCo")  # fmt: skip
    make("training_record", "rec-sam-fork", staff="sam", course="Forklift",
         completed_on="2025-06-20", expires_on="2026-06-20", provider="ForkCo")  # fmt: skip
    make("training_record", "rec-mia-food", staff="mia", course="Food hygiene",
         completed_on="2025-07-01", expires_on="2026-07-01", provider="FoodCo")  # fmt: skip
    competencies = (
        (
            "comp-mia-vat",
            "mia",
            "vat_operation",
            "competent",
            "2025-07-01",
            "2026-07-01",
            "current",
        ),
        ("comp-tom-fork", "tom", "forklift", "trainer", "2024-06-20", "2026-06-20", "current"),
        ("comp-ada-lab", "ada", "lab_testing", "competent", "2025-12-12", "2026-12-12", "current"),
        ("comp-sam-drive", "sam", "driving", "trainee", "2026-06-01", "2027-06-01", "current"),
        (
            "comp-lee-clean",
            "lee",
            "cleaning_validation",
            "competent",
            "2024-01-01",
            "2026-01-01",
            "superseded",
        ),
    )
    for code, person, skill, level, assessed, expires, status in competencies:
        make("competency", code, staff=person, skill=skill, level=level,
             assessed_on=assessed, expires_on=expires, assessor="Pat")  # fmt: skip
        if status == "superseded":
            move("competency", code, "superseded", actor=ADMIN)
    absences = (
        ("abs-ada", "ada", "holiday", "2026-06-03", "2026-06-05", "approved"),
        ("abs-tom", "tom", "sick", "2026-06-02", "2026-06-02", "approved"),
        ("abs-sam", "sam", "training", "2026-06-05", "2026-06-05", "approved"),
        ("abs-mia", "mia", "holiday", "2026-06-20", "2026-06-22", "requested"),
        ("abs-tom-may", "tom", "holiday", "2026-05-05", "2026-05-05", "approved"),
    )
    for code, person, kind, starts, ends, status in absences:
        make("absence", code, staff=person, kind=kind, starts_on=starts, ends_on=ends)
        if status == "approved":
            move("absence", code, "approved", actor=ADMIN)
    entries = (
        ("ts-mia-may", "mia", "2026-05-04", "06:00", "14:00", 0, "approved"),
        ("ts-mia-1", "mia", "2026-06-01", "06:00", "14:00", 30, "approved"),
        ("ts-mia-2", "mia", "2026-06-02", "06:00", "15:00", 30, "approved"),
        ("ts-mia-3", "mia", "2026-06-03", "06:00", "12:00", 0, "recorded"),
        ("ts-tom-1", "tom", "2026-06-01", "07:00", "15:00", 30, "approved"),
        ("ts-tom-2", "tom", "2026-06-02", "07:00", "13:00", 30, "recorded"),
        ("ts-ada", "ada", "2026-06-04", "08:00", "12:00", 0, "recorded"),
        ("ts-sam", "sam", "2026-06-05", "06:00", "14:00", 60, "approved"),
        ("ts-lee", "lee", "2026-06-06", "06:00", "10:00", 0, "recorded"),
        ("ts-mia-void", "mia", "2026-06-07", "06:00", "08:00", 0, "void"),
    )
    for code, person, work_on, starts, ends, breaks, status in entries:
        make("timesheet_entry", code, staff=person, work_on=work_on, starts_at=starts,
             ends_at=ends, break_minutes=breaks)  # fmt: skip
        if status != "recorded":
            move("timesheet_entry", code, status, actor=ADMIN)
    shifts = (
        ("shift-mia-1", "Mia Maker", "maker", "2026-06-01", "06:00", "14:00", "worked"),
        ("shift-mia-2", "Mia Maker", "maker", "2026-06-02", "06:00", "14:00", "worked"),
        ("shift-mia-3", "Mia Maker", "maker", "2026-06-03", "06:00", "12:00", "scheduled"),
        ("shift-tom-1", "Tom Packer", "packer", "2026-06-01", "07:00", "15:00", "worked"),
        ("shift-tom-2", "Tom Packer", "packer", "2026-06-02", "07:00", "13:00", "absent"),
        ("shift-ada", "Ada QA", "qa", "2026-06-04", "08:00", "16:00", "absent"),
        ("shift-sam", "Sam Driver", "driver", "2026-06-05", "06:00", "14:00", "worked"),
        ("shift-agency", "Agency Temp", "packer", "2026-06-06", "06:00", "14:00", "worked"),
        ("shift-lee", "Lee Cleaner", "cleaner", "2026-06-06", "06:00", "10:00", "worked"),
    )
    for code, name, role, shift_on, starts, ends, status in shifts:
        make("shift", code, staff_name=name, role=role, shift_on=shift_on,
             starts_at=starts, ends_at=ends)  # fmt: skip
        if status != "scheduled":
            move("shift", code, status, actor=QA)
    claims = (
        ("ot-mia-may", "mia", "2026-05-04", 60, 15000, "approved"),
        ("ot-mia", "mia", "2026-06-02", 90, 15000, "approved"),
        ("ot-tom", "tom", "2026-06-01", 60, 20000, "submitted"),
        ("ot-sam", "sam", "2026-06-06", 120, 15000, "approved"),
        ("ot-ada", "ada", "2026-06-04", 30, 15000, "approved"),
        ("ot-tom-declined", "tom", "2026-06-03", 45, 15000, "declined"),
    )
    for code, person, worked_on, minutes, multiplier, status in claims:
        make("overtime_claim", code, staff=person, worked_on=worked_on, minutes=minutes,
             multiplier_bp=multiplier, reason="cover")  # fmt: skip
        if status != "submitted":
            move("overtime_claim", code, status, actor=ADMIN)
    attempts = (
        ("att-mia-vat", "mia", "vat_operation", "2026-06-11", 8500, "pass"),
        ("att-tom-vat", "tom", "vat_operation", "2026-06-11", 6500, "fail"),
        ("att-tom-fork", "tom", "forklift", "2026-06-18", 9000, "pass"),
        ("att-ada-lab", "ada", "lab_testing", "2026-06-12", 7200, "pass"),
        ("att-sam-drive", "sam", "driving", "2026-06-19", 6800, "fail"),
    )
    for code, person, skill, attempted, score, result in attempts:
        make("assessment_attempt", code, staff=person, skill=skill, attempted_on=attempted,
             score_bp=score, pass_mark_bp=7000, result=result)  # fmt: skip
    make("refresher_plan", "plan-sam", staff="sam", skill="forklift", due_on="2026-06-20",
         session="sess-fork")  # fmt: skip
    move("refresher_plan", "plan-sam", "booked", actor=ADMIN)
    make("refresher_plan", "plan-ada", staff="ada", skill="lab_testing", due_on="2026-06-25")
    make("refresher_plan", "plan-tom", staff="tom", skill="forklift", due_on="2026-06-15")
    move("refresher_plan", "plan-tom", "booked", actor=ADMIN)
    move("refresher_plan", "plan-tom", "completed", actor=ADMIN)
    make("refresher_plan", "plan-mia", staff="mia", skill="vat_operation", due_on="2026-07-10")


def test_workforce_integrity_june_hours(seeded: SeedStore) -> None:
    _workforce_scenario(seeded)
    result = workforce_integrity_report(seeded, "2026-06")
    staff = section(result, "staff")
    assert staff["staff"] == 5
    assert staff["staff_by_status"] == {"active": 3, "left": 1, "on_leave": 1}
    assert staff["employed"] == 4
    assert staff["started_in_period"] == ["sam"]
    rates = section(staff, "hourly_rate_cents")
    assert rates["total"] == 7600
    assert rates["median"] == 1900
    tenure = section(staff, "tenure_days")
    assert tenure["total"] == 4251
    assert tenure["median"] == 911
    timesheets = section(result, "timesheets")
    assert timesheets["entries"] == 9
    assert timesheets["live_entries"] == 8
    assert timesheets["paid_minutes"] == 3000
    assert timesheets["span_minutes"] == 3180
    assert timesheets["break_minutes"] == 180
    assert timesheets["approved_minutes"] == 1830
    assert timesheets["approved_share_bp"] == 5000
    assert timesheets["long_staff_days"] == ["mia@2026-06-02"]
    assert timesheets["entries_on_approved_absence"] == ["ts-ada", "ts-sam", "ts-tom-2"]
    assert timesheets["entries_by_left_staff"] == ["ts-lee"]
    assert section(timesheets, "paid_minutes_by_role")["maker"] == 1320
    shifts = section(result, "shifts")
    assert shifts["shifts"] == 9
    assert shifts["worked_shifts"] == 6
    assert shifts["worked_minutes"] == 2640
    assert shifts["matched_worked_minutes"] == 2160
    assert shifts["unmatched_worked_shifts"] == ["shift-agency"]
    assert shifts["timesheet_variance_minutes"] == 840
    assert shifts["worked_shifts_without_timesheet"] == []
    assert shifts["timesheets_without_worked_shift"] == ["ts-ada", "ts-mia-3", "ts-tom-2"]
    assert shifts["worked_on_approved_absence"] == ["shift-sam"]
    overtime = section(result, "overtime")
    assert overtime["claims"] == 5
    assert overtime["approved_minutes"] == 240
    assert overtime["approved_pay_cents"] == 11_550
    assert overtime["approved_share_of_paid_bp"] == 800
    assert overtime["claims_without_timesheet"] == ["ot-sam"]
    assert overtime["claims_on_approved_absence"] == ["ot-ada"]
    absences = section(result, "absences")
    assert absences["approved_days"] == 5
    assert absences["days_by_kind"] == {"holiday": 3, "sick": 1, "training": 1}
    assert absences["peak_absent"] == 2
    assert section(absences, "beside_by_status")["requested"] == {"absences": 1, "clipped_days": 3}


def test_workforce_integrity_june_training(seeded: SeedStore) -> None:
    _workforce_scenario(seeded)
    training_result = workforce_integrity_report(seeded, "2026-06")
    training = section(training_result, "training")
    assert training["courses"] == 4
    assert training["mandatory_courses"] == ["course-fork", "course-vat"]
    assert training["sessions"] == 3
    assert training["capacity"] == 6
    assert training["enrolments"] == 7
    assert training["attended"] == 2
    assert training["attendance_bp"] == 6667
    assert training["attended_minutes"] == 240
    assert training["records_completed"] == 3
    assert training["records_expiring_in_period"] == ["rec-sam-fork"]
    assert training["records_expired_at_period_end"] == ["rec-sam-fork"]
    by_session = section(training, "by_session")
    assert section(by_session, "sess-vat")["fill_bp"] == 10_000
    assert section(by_session, "sess-fork")["seated"] == 2
    assessments = section(training_result, "assessments")
    assert assessments["attempts"] == 5
    assert assessments["passes"] == 3
    assert assessments["pass_bp"] == 6000
    assert section(assessments, "score_bp")["total"] == 38_000
    assert section(section(assessments, "by_skill"), "vat_operation")["pass_bp"] == 5000
    refreshers = section(training_result, "refreshers")
    assert refreshers["plans_due"] == 3
    assert refreshers["completion_bp"] == 3333
    assert refreshers["live_overdue_at_period_end"] == ["plan-ada", "plan-sam"]
    competency = section(training_result, "competency")
    assert competency["current"] == 4
    assert competency["unexpired_at_period_end"] == 3
    assert competency["holders"] == 2
    assert competency["expiring_in_period"] == ["comp-tom-fork"]
    assert competency["mandatory_required_cover"] == 8
    assert competency["mandatory_covered"] == 2
    assert competency["mandatory_compliance_bp"] == 2500
    assert len(competency["mandatory_gaps"]) == 6  # type: ignore[arg-type]
    cycle = section(training_result, "cycle")
    assert cycle["paid_minutes"] == 3000
    assert cycle["timesheet_variance_minutes"] == 840
    assert cycle["overtime_pay_cents"] == 11_550
    assert cycle["absence_days"] == 5
    assert cycle["conflict_codes"] == ["ot-ada", "ts-ada", "ts-sam", "ts-tom-2"]
    previous = section(training_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["paid_minutes"] == 480
    assert previous["overtime_pay_cents"] == 3000
    assert previous["absence_days"] == 1
    assert previous["attended_enrolments"] == 1
    assert previous["paid_minutes_delta"] == 2520
    gaps = section(training_result, "gaps")
    assert gaps["payroll_tax_cents"] is None
    assert gaps["training_cost_cents"] is None


def test_workforce_integrity_empty(seeded: SeedStore) -> None:
    empty = workforce_integrity_report(seeded, "2026-06")
    assert section(empty, "staff")["staff"] == 0
    assert section(empty, "timesheets")["paid_minutes"] == 0
    assert section(empty, "assessments")["pass_bp"] is None
    assert section(empty, "competency")["mandatory_compliance_bp"] is None
    assert section(empty, "cycle")["conflict_codes"] == []


def test_workforce_integrity_cli(cli_admin: Cli) -> None:
    workforce = cli_admin.group("workforce")
    report = workforce.json("workforce-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["staff"]["staff"] == 0
    assert report["gaps"]["pension_cents"] is None
    text = workforce.ok("workforce-integrity", "2026-06").out
    assert "pension_cents" in text
