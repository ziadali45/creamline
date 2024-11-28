"""Workforce declarations: staff, training, absence."""

from creamline.declarations import choice, count, date_field, integer, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("workforce", "staff members, training records, absence")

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
    choice(
        "skill",
        "vat_operation",
        "affinage",
        "forklift",
        "lab_testing",
        "driving",
        "cleaning_validation",
        required=True,
    ),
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
