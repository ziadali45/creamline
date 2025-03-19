"""Aging declarations: caves, wheels, affinage tasks, rind care."""

from creamline.declarations import (
    SEVERITIES,
    bp,
    choice,
    count,
    date_field,
    grams,
    integer,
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
    choice("severity", *SEVERITIES, required=True),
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


WHEEL_RESERVATION = area.declare(
    "wheel_reservation",
    ref("wheel", "cheese_wheel", required=True, help="wheel held for a customer"),
    text("customer_name", required=True, help="who the wheel is held for"),
    date_field("reserved_on", required=True, help="date reserved"),
    date_field("collect_by", required=True, help="collection deadline"),
    integer("deposit_cents", minimum=0, default=0, help="deposit taken"),
    flow="held>collected|released|expired",
    summary="One wheel held for a named customer. A wheel holds "
    "one live reservation, collection is promised after "
    "reserving, and deposits on expired holds are named.",
)

AFFINAGE_PLAN = area.declare(
    "affinage_plan",
    text("style", required=True, help="cheese style the plan governs"),
    count("target_age_days", required=True, minimum=1, help="days to maturity"),
    count("turn_interval_days", required=True, minimum=1, help="turning cadence"),
    count("wash_interval_days", minimum=0, default=0, help="washing cadence, 0 is none"),
    mdeg("target_temp_mdeg", required=True, minimum=-5000, maximum=30000),
    bp("target_humidity_bp", required=True, minimum=0, maximum=10000),
    flow="active>retired",
    summary="The affinage regime for one style: target age, "
    "turning and washing cadence, cave conditions. One active "
    "plan per style, so task scheduling has one source.",
)

CAVE_EXCURSION = area.declare(
    "cave_excursion",
    ref("room", "aging_room", required=True, help="room that excursed"),
    date_field("started_on", required=True, help="date the excursion began"),
    date_field("ended_on", required=True, help="date conditions recovered"),
    mdeg("peak_temp_mdeg", required=True, minimum=-10000, maximum=40000),
    choice(
        "cause",
        "door_left_open",
        "cooler_failure",
        "power_cut",
        "defrost",
        required=True,
    ),
    count("wheels_affected", minimum=0, default=0, help="wheels in the room"),
    flow="recorded>void",
    summary="One cave temperature excursion with its cause. "
    "Duration and wheels affected are reported by room and "
    "cause, so repeat cooler failures cannot hide as weather.",
)

GRADING_PANEL = area.declare(
    "grading_panel",
    date_field("panel_on", required=True, help="date the panel sits"),
    text("chair", required=True, help="panel chair"),
    count("member_count", required=True, minimum=2, help="scorers on the panel"),
    flow="scheduled>held|cancelled",
    summary="One grading panel session. A panel is held only "
    "once scores exist; per-wheel averages and scorer spread "
    "come from panel scores, never a single palate.",
)

PANEL_SCORE = area.declare(
    "panel_score",
    ref("panel", "grading_panel", required=True, help="panel scoring"),
    ref("wheel", "cheese_wheel", required=True, help="wheel scored"),
    text("scorer", required=True, help="who scored"),
    count("appearance_score", required=True, minimum=0, maximum=100),
    count("texture_score", required=True, minimum=0, maximum=100),
    count("flavour_score", required=True, minimum=0, maximum=100),
    flow="recorded>void",
    summary="One scorer's marks for one wheel at one panel. A "
    "scorer marks a wheel once per panel; the panel grade is "
    "the band of the mean across scorers and aspects.",
)
