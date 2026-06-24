"""Workforce integrity: hours, absence, overtime, and training agreed.

Timesheet, roster, labour, compliance, session, and assessment
reports each state one family. None agrees the whole period:
whether paid minutes match worked shifts, whether overtime and
training sit on absence days, whether sessions produced records,
and whether mandatory cover still stands at period end. This
report makes those agreements. Payroll tax, pension, training
cost, and staff satisfaction are not recorded: ``None``.
"""

from __future__ import annotations

from typing import cast

from creamline.declarations import Record
from creamline.domain_workforce_depth import overtime_pay_cents, paid_minutes
from creamline.domain_workforce_sections import (
    absence_cells,
    approved_absence_days,
    overtime_cells,
    shift_cells,
    staff_cells,
    timesheet_cells,
    workforce_day,
)
from creamline.domain_workforce_training_sections import (
    assessment_cells,
    competency_cells,
    refresher_cells,
    training_cells,
)
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import int_field, period_bounds, previous_period

_WORKFORCE_BASIS = {
    "cohort": "timesheets, shifts, overtime, sessions, assessments, and "
    "refresher plans dated in the period; absences clipped to it",
    "staff": "employed means active or on leave; tenure to period end",
    "timesheets": "live entries, paid minutes span minus break; approved beside",
    "shifts": "worked shift minutes joined to timesheets by staff name case-folded",
    "overtime": "pay at hourly rate times multiplier, floored per claim",
    "absences": "approved windows clipped; requested/declined/cancelled beside",
    "training": "sessions in period, enrolment outcomes, records completed or expiring",
    "competency": "mandatory cover at period end by unexpired competent/trainer "
    "competency or unexpired training record under the course title",
    "previous": "paid minutes, approved overtime pay, absence days, and attended "
    "enrolments derived the same way over the previous period",
    "gaps": "payroll tax, pension, training cost, satisfaction unrecorded, None",
}

_WORKFORCE_GAPS = {
    "payroll_tax_cents": None,
    "pension_cents": None,
    "training_cost_cents": None,
    "staff_satisfaction_bp": None,
    "absence_paid": None,
}


def _workforce_headline(
    staff: dict[str, Record],
    entries: list[Record],
    claims: list[Record],
    absences: list[Record],
    sessions: list[Record],
    enrolments: list[Record],
    period: str,
) -> dict[str, int]:
    start, end = period_bounds(period)
    period_entries = [
        row for row in in_period(entries, "work_on", period) if row["status"] != "void"
    ]
    approved_claims = [
        row for row in in_period(claims, "worked_on", period) if row["status"] == "approved"
    ]
    session_codes = {
        str(row["code"]) for row in sessions if start <= workforce_day(row, "session_on") <= end
    }
    return {
        "paid_minutes": sum(paid_minutes(row) for row in period_entries),
        "overtime_pay_cents": sum(
            overtime_pay_cents(row, int_field(staff.get(str(row["staff"]), {}),
                                              "hourly_rate_cents"))
            for row in approved_claims),
        "absence_days": len(approved_absence_days(absences, start, end)),
        "attended_enrolments": sum(1 for row in enrolments
                                   if str(row["session"]) in session_codes
                                   and row["status"] == "attended"),
    }  # fmt: skip


def workforce_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Hours, absence, overtime, and training agreement for a period."""
    workforce_start, workforce_end = period_bounds(period)
    staff_rows = store.all_records("staff_member")
    staff = {str(row["code"]): row for row in staff_rows}
    all_entries = store.all_records("timesheet_entry")
    entries = in_period(all_entries, "work_on", period)
    shifts = in_period(store.all_records("shift"), "shift_on", period)
    all_claims = store.all_records("overtime_claim")
    claims = in_period(all_claims, "worked_on", period)
    absences = store.all_records("absence")
    absence_days = approved_absence_days(absences, workforce_start, workforce_end)
    courses = store.all_records("training_course")
    sessions = store.all_records("course_session")
    enrolments = store.all_records("session_enrolment")
    records = store.all_records("training_record")
    attempts = store.all_records("assessment_attempt")
    plans = store.all_records("refresher_plan")
    competencies = store.all_records("competency")
    headline = _workforce_headline(
        staff, all_entries, all_claims, absences, sessions, enrolments, period
    )
    previous = _workforce_headline(
        staff, all_entries, all_claims, absences, sessions, enrolments, previous_period(period)
    )
    timesheet_section = timesheet_cells(entries, staff, absence_days)
    shift_section = shift_cells(shifts, entries, staff, absence_days)
    overtime_section = overtime_cells(
        claims, entries, staff, absence_days, headline["paid_minutes"]
    )
    training_section = training_cells(
        courses, sessions, enrolments, records, staff, workforce_start, workforce_end
    )
    assessment_section = assessment_cells(attempts, workforce_start, workforce_end)
    competency_section = competency_cells(
        competencies, courses, records, staff, workforce_start, workforce_end
    )
    workforce_sections: dict[str, object] = {
        "staff": staff_cells(staff_rows, workforce_start, workforce_end),
        "timesheets": timesheet_section,
        "shifts": shift_section,
        "overtime": overtime_section,
        "absences": absence_cells(absences, staff, workforce_start, workforce_end),
        "training": training_section,
        "assessments": assessment_section,
        "refreshers": refresher_cells(plans, workforce_start, workforce_end),
        "competency": competency_section,
        "cycle": {
            "paid_minutes": headline["paid_minutes"],
            "worked_shift_minutes": shift_section["worked_minutes"],
            "matched_shift_minutes": shift_section["matched_worked_minutes"],
            "timesheet_variance_minutes": shift_section["timesheet_variance_minutes"],
            "overtime_minutes": overtime_section["approved_minutes"],
            "overtime_pay_cents": overtime_section["approved_pay_cents"],
            "absence_days": headline["absence_days"],
            "attended_enrolments": headline["attended_enrolments"],
            "assessment_pass_bp": assessment_section["pass_bp"],
            "mandatory_compliance_bp": competency_section["mandatory_compliance_bp"],
            "conflict_codes": sorted(
                cast("list[str]", timesheet_section["entries_on_approved_absence"])
                + cast("list[str]", overtime_section["claims_on_approved_absence"])
            ),
        },
        "previous": previous_section(
            period,
            previous,
            paid_minutes_delta=headline["paid_minutes"] - previous["paid_minutes"],
            overtime_pay_delta_cents=headline["overtime_pay_cents"]
            - previous["overtime_pay_cents"],
        ),
    }
    return analytics_report(
        period, _WORKFORCE_BASIS, workforce_sections, gaps=dict(_WORKFORCE_GAPS)
    )
