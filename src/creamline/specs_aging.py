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
    text("name", required=True),
    count("capacity_wheels", required=True, minimum=1),
    mdeg("temperature_mdeg", minimum=-5000, maximum=30000),
    bp("humidity_bp", minimum=0, maximum=10000),
    text("location"),
    flow="active>maintenance|archived; maintenance>active|archived",
    summary="An aging cave or room with wheel capacity and target temperature and humidity.",
)

CHEESE_WHEEL = area.declare(
    "cheese_wheel",
    ref("run", "moulding_run", required=True),
    ref("room", "aging_room", required=True),
    grams("weight_grams", required=True, minimum=1),
    grams("current_weight_grams", minimum=0, default=0),
    date_field("made_on", required=True),
    count("min_age_days", minimum=0, default=60),
    text("style"),
    flow="aging>ready|discarded; ready>sold|cut|discarded",
    summary="One wheel aging in a room. It may move to ready only "
    "after its minimum age; weight loss against moulding weight is "
    "reported in basis points.",
)

AFFINAGE_TASK = area.declare(
    "affinage_task",
    ref("wheel", "cheese_wheel", required=True),
    choice("task_type", ("turn", "wash", "brush", "oil", "inspect"), required=True),
    date_field("due_on", required=True),
    count("interval_days", minimum=0, default=7),
    date_field("done_on"),
    flow="pending>done|skipped",
    summary="A scheduled rind-care task for one wheel: turning, "
    "washing, brushing, oiling, inspection. Completing a task with "
    "an interval schedules the next occurrence.",
)

RIND_TREATMENT = area.declare(
    "rind_treatment",
    ref("wheel", "cheese_wheel", required=True),
    choice("treatment", ("wash", "brine_wipe", "oil", "cloth", "wax"), required=True),
    date_field("treated_on", required=True),
    text("notes"),
    flow="recorded>void",
    summary="A recorded rind treatment applied to a wheel.",
)

WHEEL_MOVEMENT = area.declare(
    "wheel_movement",
    ref("wheel", "cheese_wheel", required=True),
    ref("from_room", "aging_room", required=True),
    ref("to_room", "aging_room", required=True),
    date_field("moved_on", required=True),
    text("reason"),
    flow="recorded>void",
    summary="One wheel moved between aging rooms. Recording the "
    "movement moves the wheel, bounded by destination capacity; "
    "voiding moves it back while it still sits in the "
    "destination room.",
)
