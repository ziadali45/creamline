"""Workforce declarations: staff, training, absence."""

from creamline.declarations import choice, date_field, integer, ref, text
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
