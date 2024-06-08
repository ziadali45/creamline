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
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("aging", "aging caves, wheels, affinage, rind care")

area.add(
    entity(
        "aging_room",
        summary="An aging cave or room with wheel capacity and target temperature and humidity.",
        flow="active>maintenance|archived; maintenance>active|archived",
        fields=(
            text("name", required=True),
            count("capacity_wheels", required=True, minimum=1),
            mdeg("temperature_mdeg", minimum=-5000, maximum=30000),
            bp("humidity_bp", minimum=0, maximum=10000),
            text("location"),
        ),
    )
)

area.add(
    entity(
        "cheese_wheel",
        summary="One wheel aging in a room. It may move to ready only "
        "after its minimum age; weight loss against moulding weight is "
        "reported in basis points.",
        flow="aging>ready|discarded; ready>sold|cut|discarded",
        fields=(
            ref("run", "moulding_run", required=True),
            ref("room", "aging_room", required=True),
            grams("weight_grams", required=True, minimum=1),
            grams("current_weight_grams", minimum=0, default=0),
            date_field("made_on", required=True),
            count("min_age_days", minimum=0, default=60),
            text("style"),
        ),
    )
)

area.add(
    entity(
        "affinage_task",
        summary="A scheduled rind-care task for one wheel: turning, "
        "washing, brushing, oiling, inspection. Completing a task with "
        "an interval schedules the next occurrence.",
        flow="pending>done|skipped",
        fields=(
            ref("wheel", "cheese_wheel", required=True),
            choice("task_type", ("turn", "wash", "brush", "oil", "inspect"), required=True),
            date_field("due_on", required=True),
            count("interval_days", minimum=0, default=7),
            date_field("done_on"),
        ),
    )
)

area.add(
    entity(
        "rind_treatment",
        summary="A recorded rind treatment applied to a wheel.",
        flow="recorded>void",
        fields=(
            ref("wheel", "cheese_wheel", required=True),
            choice("treatment", ("wash", "brine_wipe", "oil", "cloth", "wax"), required=True),
            date_field("treated_on", required=True),
            text("notes"),
        ),
    )
)
