"""Workforce declarations: staff, training, absence."""

from creamline.declarations import boolean, bp, choice, count, date_field, integer, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("workforce", "staff members, training records, absence")

SKILLS = (
    "vat_operation",
    "affinage",
    "forklift",
    "lab_testing",
    "driving",
    "cleaning_validation",
)

STAFF_MEMBER = area.declare(
    "staff_member",
    text("name", required=True, help="display name of the staff member"),
    choice(
        "role", "maker", "qa", "packer", "driver", "cleaner", "manager", "office", required=True
    ),
    date_field("started_on", required=True, help="date this staff member was started"),
    integer("hourly_rate_cents", minimum=0, default=0),
    text("food_hygiene_level"),
    flow="active>on_leave|left; on_leave>active|left",
    summary="One employee. Training and absence attach here; "
    "shifts in operations name the same people on the rota.",
)

TRAINING_RECORD = area.declare(
    "training_record",
    ref("staff", "staff_member", required=True, help="staff member for this training record"),
    text("course", required=True),
    date_field("completed_on", required=True),
    date_field("expires_on", help="expires on of this training record"),
    text("provider", help="provider of this training record"),
    flow="recorded>void",
    summary="One completed training course. Expiry must follow "
    "completion; summaries surface records expiring inside a "
    "window so refresher training is booked in time.",
)

ABSENCE = area.declare(
    "absence",
    ref("staff", "staff_member", required=True, help="staff member for this absence"),
    choice("kind", "holiday", "sick", "unpaid", "training", required=True),
    date_field("starts_on", required=True, help="starts on of this absence"),
    date_field("ends_on", required=True, help="ends on of this absence"),
    flow="requested>approved|declined; approved>cancelled",
    summary="One absence window. Approval needs a second actor; "
    "the same person may not hold overlapping requested or "
    "approved absences.",
)

SHIFT_SWAP = area.declare(
    "shift_swap",
    ref("requester", "staff_member", required=True, help="person giving up the shift"),
    ref("counterpart", "staff_member", required=True, help="person taking the shift"),
    date_field("shift_on", required=True, help="date of the shift being swapped"),
    choice("shift_label", "early", "late", "night", required=True),
    text("reason", required=True, help="why the swap is needed"),
    flow="requested>accepted|declined|cancelled",
    summary="One rota swap between two people. The counterpart may "
    "not be on approved absence that day, and a person holds only "
    "one open swap request per shift.",
)

OVERTIME_CLAIM = area.declare(
    "overtime_claim",
    ref("staff", "staff_member", required=True, help="person who worked the overtime"),
    date_field("worked_on", required=True, help="date the extra hours were worked"),
    count("minutes", required=True, minimum=15, maximum=960, help="overtime minutes claimed"),
    count(
        "multiplier_bp",
        minimum=10000,
        maximum=30000,
        default=15000,
        help="pay multiplier in basis points, 15000 is time-and-a-half",
    ),
    text("reason", required=True, help="what the overtime covered"),
    flow="submitted>approved|declined",
    summary="Extra hours beyond the rota. Approval is segregated "
    "from the claimant's creator, one live claim per person per "
    "day, and pay is minutes at the hourly rate times multiplier.",
)

COMPETENCY = area.declare(
    "competency",
    ref("staff", "staff_member", required=True, help="person assessed for the skill"),
    choice("skill", *SKILLS, required=True),
    choice("level", "trainee", "competent", "trainer", required=True),
    date_field("assessed_on", required=True, help="date the assessment happened"),
    date_field("expires_on", required=True, help="date the competency lapses"),
    text("assessor", required=True, help="who signed off the assessment"),
    flow="current>superseded|revoked",
    summary="One assessed skill at one level. A person holds one "
    "current record per skill; coverage reporting counts competent "
    "and trainer levels against the skills the creamery needs.",
)

TIMESHEET_ENTRY = area.declare(
    "timesheet_entry",
    ref("staff", "staff_member", required=True, help="person whose hours these are"),
    date_field("work_on", required=True, help="date the hours were worked"),
    text("starts_at", required=True, help="clock-in time as HH:MM"),
    text("ends_at", required=True, help="clock-out time as HH:MM"),
    count("break_minutes", minimum=0, maximum=240, default=0, help="unpaid break minutes"),
    flow="recorded>approved|void",
    summary="One worked span. Windows may not overlap for the same "
    "person on the same day, breaks must fit inside the span, and "
    "paid minutes are span minus break, never negative.",
)


TRAINING_COURSE = area.declare(
    "training_course",
    text("title", required=True, help="course title as certificated"),
    choice("skill", *SKILLS, required=True),
    count("duration_minutes", required=True, minimum=15, help="scheduled course length"),
    count("validity_months", required=True, minimum=1, maximum=60, help="certificate life"),
    boolean("mandatory", default=0, help="every active staff member must hold it"),
    flow="active>retired",
    summary="One course in the training catalogue, bound to a skill. "
    "A title is active once per skill, validity states how long "
    "the certificate lives, and mandatory courses drive the "
    "compliance report for every active staff member.",
)

COURSE_SESSION = area.declare(
    "course_session",
    ref("course", "training_course", required=True, help="course being delivered"),
    date_field("session_on", required=True, help="date the session runs"),
    text("trainer", required=True, help="who delivers the session"),
    count("capacity", required=True, minimum=1, maximum=60, help="seats in the room"),
    text("location", help="where the session runs"),
    flow="scheduled>held|cancelled",
    summary="One dated delivery of a training course. Sessions run "
    "only for active courses, enrolments may not exceed seats, "
    "and a session is held only when somebody actually attended.",
)

SESSION_ENROLMENT = area.declare(
    "session_enrolment",
    ref("session", "course_session", required=True, help="session enrolled on"),
    ref("staff", "staff_member", required=True, help="person enrolled"),
    flow="enrolled>attended|no_show|cancelled",
    summary="One person's seat on one session. A person enrols once "
    "per session, seats are bounded by room capacity, and marking "
    "attendance writes the training record with its expiry "
    "computed from the course validity.",
)

ASSESSMENT_ATTEMPT = area.declare(
    "assessment_attempt",
    ref("staff", "staff_member", required=True, help="person assessed"),
    choice("skill", *SKILLS, required=True),
    date_field("attempted_on", required=True, help="date of the attempt"),
    bp("score_bp", required=True, minimum=0, maximum=10000, help="score in basis points"),
    bp("pass_mark_bp", minimum=1, maximum=10000, default=7000, help="pass threshold"),
    choice("result", "pass", "fail", required=True),
    flow="recorded>void",
    summary="One scored assessment attempt. The verdict must match "
    "the score against the pass mark, one attempt per person, "
    "skill, and day, and pass rates report by skill so weak "
    "training shows up before an audit does.",
)

REFRESHER_PLAN = area.declare(
    "refresher_plan",
    ref("staff", "staff_member", required=True, help="person due a refresher"),
    choice("skill", *SKILLS, required=True),
    date_field("due_on", required=True, help="date the refresher is due by"),
    ref("session", "course_session", help="session booked to cover it"),
    flow="planned>booked|cancelled; booked>completed|cancelled",
    summary="A planned refresher for a lapsing competency. One live "
    "plan per person and skill; the builder strikes plans from "
    "competencies expiring inside the window so renewals are "
    "booked before cover lapses, not after.",
)
