"""Aging declarations: caves, wheels, affinage tasks, rind care."""

from creamline.declarations import (
    bp,
    choice,
    count,
    date_field,
    grams,
    mdeg,
    ref,
    text,
)
from creamline.registry import REGISTRY

area = REGISTRY.area("aging", "aging caves, wheels, affinage, rind care")

AGING_ROOM = area.declare(
    "aging_room",
    text("name", required=True, help="display name of the aging room"),
    count("capacity_wheels", required=True, minimum=1),
    mdeg("temperature_mdeg", minimum=-5000, maximum=30000),
    bp("humidity_bp", minimum=0, maximum=10000),
    text("location", help="location of this aging room"),
    flow="active>maintenance|archived; maintenance>active|archived",
    summary="An aging cave or room with wheel capacity and target temperature and humidity.",
)

CHEESE_WHEEL = area.declare(
    "cheese_wheel",
    ref("run", "moulding_run", required=True, help="moulding run for this cheese wheel"),
    ref("room", "aging_room", required=True, help="aging room for this cheese wheel"),
    grams("weight_grams", required=True, minimum=1, help="weight grams of this cheese wheel"),
    grams("current_weight_grams", minimum=0, default=0),
    date_field("made_on", required=True, help="date this cheese wheel was made"),
    count("min_age_days", minimum=0, default=60),
    text("style"),
    flow="aging>ready|discarded; ready>sold|cut|discarded",
    summary="One wheel aging in a room. It may move to ready only "
    "after its minimum age; weight loss against moulding weight is "
    "reported in basis points.",
)

AFFINAGE_TASK = area.declare(
    "affinage_task",
    ref("wheel", "cheese_wheel", required=True, help="cheese wheel for this affinage task"),
    choice("task_type", "turn", "wash", "brush", "oil", "inspect", required=True),
    date_field("due_on", required=True, help="date this affinage task was due"),
    count("interval_days", minimum=0, default=7),
    date_field("done_on", help="done on of this affinage task"),
    flow="pending>done|skipped",
    summary="A scheduled rind-care task for one wheel: turning, "
    "washing, brushing, oiling, inspection. Completing a task with "
    "an interval schedules the next occurrence.",
)

RIND_TREATMENT = area.declare(
    "rind_treatment",
    ref("wheel", "cheese_wheel", required=True, help="cheese wheel for this rind treatment"),
    choice("treatment", "wash", "brine_wipe", "oil", "cloth", "wax", required=True),
    date_field("treated_on", required=True),
    text("notes", help="notes of this rind treatment"),
    flow="recorded>void",
    summary="A recorded rind treatment applied to a wheel.",
)

WHEEL_MOVEMENT = area.declare(
    "wheel_movement",
    ref("wheel", "cheese_wheel", required=True, help="cheese wheel for this wheel movement"),
    ref("from_room", "aging_room", required=True),
    ref("to_room", "aging_room", required=True),
    date_field("moved_on", required=True, help="date this wheel movement was moved"),
    text("reason", help="reason of this wheel movement"),
    flow="recorded>void",
    summary="One wheel moved between aging rooms. Recording the "
    "movement moves the wheel, bounded by destination capacity; "
    "voiding moves it back while it still sits in the "
    "destination room.",
)


CAVE_READING = area.declare(
    "cave_reading",
    ref("room", "aging_room", required=True, help="aging room for this cave reading"),
    date_field("recorded_on", required=True, help="date this cave reading was recorded"),
    mdeg("temperature_mdeg", required=True, minimum=-10000, maximum=40000),
    bp("humidity_bp", required=True, minimum=0, maximum=10000),
    choice("source", "manual", "logger", "alarm", required=True, default="manual"),
    text("notes", help="notes of this cave reading"),
    flow="recorded>void",
    summary="One temperature and humidity observation in an aging "
    "room, from a manual check, a data logger, or an alarm event. "
    "Excursions are judged against the room targets in reports.",
)

RIND_DEFECT = area.declare(
    "rind_defect",
    ref("wheel", "cheese_wheel", required=True, help="cheese wheel for this rind defect"),
    choice(
        "defect_type",
        "mould_bloom",
        "cracks",
        "slime",
        "mites",
        "discolouration",
        "soft_spot",
        required=True,
    ),
    choice("severity", "minor", "major", "critical", required=True),
    date_field("detected_on", required=True),
    text("action_taken"),
    date_field("resolved_on"),
    flow="open>treated|condemned; treated>resolved|condemned",
    summary="A rind defect found on one wheel. An unresolved "
    "critical defect blocks the wheel moving to ready; condemned "
    "defects are the record that a wheel was written off for rind "
    "condition rather than age or weight.",
)

WHEEL_WEIGHING = area.declare(
    "wheel_weighing",
    ref("wheel", "cheese_wheel", required=True, help="cheese wheel for this wheel weighing"),
    date_field("weighed_on", required=True),
    grams("weight_grams", required=True, minimum=1, help="weight grams of this wheel weighing"),
    text("scale"),
    flow="recorded>void",
    summary="One weighing of an aging wheel. Recording updates the "
    "wheel current weight; voiding restores the previous weighing "
    "or the moulding weight. Weighings may not be backdated before "
    "the latest recorded weighing for the wheel.",
)
