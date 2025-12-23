"""Moulding declarations: runs, press cycles, brine, immersions."""

from creamline.declarations import (
    bp,
    choice,
    count,
    date_field,
    grams,
    mdeg,
    ml,
    ref,
    text,
)
from creamline.registry import REGISTRY

area = REGISTRY.area("moulding", "moulding, pressing, brining")

MOULDING_RUN = area.declare(
    "moulding_run",
    ref("batch", "vat_batch", required=True),
    date_field("moulded_on", required=True),
    count("mould_count", required=True, minimum=1),
    grams("wheel_weight_grams", required=True, minimum=1),
    grams("total_grams", required=True, minimum=1),
    text("mould_type"),
    flow="planned>moulding|abandoned; moulding>pressing|abandoned; pressing>completed|abandoned",
    summary="Curd from one batch moulded into wheels. Count times "
    "target wheel weight must reconcile with the total mass, and "
    "the total cannot exceed the batch's actual cheese mass.",
)

PRESS_CYCLE = area.declare(
    "press_cycle",
    ref("run", "moulding_run", required=True),
    count("sequence", required=True, minimum=1),
    count("pressure_kpa", required=True, minimum=0),
    count("minutes", required=True, minimum=0),
    count("actual_minutes", minimum=0, default=0),
    flow="pending>done|skipped",
    summary="One ordered pressing cycle: pressure and minutes. "
    "Cycles complete in sequence like make steps.",
)

BRINE_BATCH = area.declare(
    "brine_batch",
    text("name", required=True, help="display name of the brine batch"),
    bp("concentration_bp", required=True, minimum=0, maximum=3000),
    ml("volume_ml", required=True, minimum=1),
    date_field("made_on", required=True),
    count("reuse_count", minimum=0, default=0),
    count("max_reuses", minimum=1, default=20),
    flow="active>spent|archived; spent>archived",
    summary="A brine tank batch: salt concentration in basis "
    "points (2000 = 20%), volume, and a reuse limit. Each "
    "immersion consumes one reuse.",
)

BRINE_IMMERSION = area.declare(
    "brine_immersion",
    ref("brine", "brine_batch", required=True),
    ref("run", "moulding_run", required=True),
    count("wheel_count", required=True, minimum=1),
    date_field("immersed_on", required=True),
    count("planned_hours", required=True, minimum=1),
    date_field("removed_on"),
    flow="immersed>removed|void",
    summary="Wheels from one moulding run immersed in brine for a "
    "planned number of hours. Brine must be active, in the "
    "concentration band, and inside its reuse limit.",
)

BRINE_TEST = area.declare(
    "brine_test",
    ref("brine", "brine_batch", required=True),
    date_field("tested_on", required=True),
    bp("concentration_bp", required=True, minimum=0, maximum=3000),
    count("ph_centi", minimum=0, maximum=1400),
    mdeg("temperature_mdeg", minimum=-5000, maximum=40000),
    choice("action", "none", "salt_added", "water_added", "replaced", default="none"),
    grams("salt_added_grams", minimum=0, default=0),
    flow="recorded>void",
    summary="One brine strength check. Concentration drifts as "
    "wheels give up moisture; the report computes salt needed "
    "to restore the 2000 bp target from tank volume and the "
    "latest reading, instead of topping up by guess.",
)
