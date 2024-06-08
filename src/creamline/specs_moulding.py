"""Moulding declarations: runs, press cycles, brine, immersions."""

from creamline.declarations import (
    bp,
    count,
    date_field,
    grams,
    ml,
    ref,
    text,
)
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("moulding", "moulding, pressing, brining")

area.add(
    entity(
        "moulding_run",
        summary="Curd from one batch moulded into wheels. Count times "
        "target wheel weight must reconcile with the total mass, and "
        "the total cannot exceed the batch's actual cheese mass.",
        flow=(
            "planned>moulding|abandoned; moulding>pressing|abandoned; pressing>completed|abandoned"
        ),
        fields=(
            ref("batch", "vat_batch", required=True),
            date_field("moulded_on", required=True),
            count("mould_count", required=True, minimum=1),
            grams("wheel_weight_grams", required=True, minimum=1),
            grams("total_grams", required=True, minimum=1),
            text("mould_type"),
        ),
    )
)

area.add(
    entity(
        "press_cycle",
        summary="One ordered pressing cycle: pressure and minutes. "
        "Cycles complete in sequence like make steps.",
        flow="pending>done|skipped",
        fields=(
            ref("run", "moulding_run", required=True),
            count("sequence", required=True, minimum=1),
            count("pressure_kpa", required=True, minimum=0),
            count("minutes", required=True, minimum=0),
            count("actual_minutes", minimum=0, default=0),
        ),
    )
)

area.add(
    entity(
        "brine_batch",
        summary="A brine tank batch: salt concentration in basis "
        "points (2000 = 20%), volume, and a reuse limit. Each "
        "immersion consumes one reuse.",
        flow="active>spent|archived; spent>archived",
        fields=(
            text("name", required=True),
            bp("concentration_bp", required=True, minimum=0, maximum=3000),
            ml("volume_ml", required=True, minimum=1),
            date_field("made_on", required=True),
            count("reuse_count", minimum=0, default=0),
            count("max_reuses", minimum=1, default=20),
        ),
    )
)

area.add(
    entity(
        "brine_immersion",
        summary="Wheels from one moulding run immersed in brine for a "
        "planned number of hours. Brine must be active, in the "
        "concentration band, and inside its reuse limit.",
        flow="immersed>removed|void",
        fields=(
            ref("brine", "brine_batch", required=True),
            ref("run", "moulding_run", required=True),
            count("wheel_count", required=True, minimum=1),
            date_field("immersed_on", required=True),
            count("planned_hours", required=True, minimum=1),
            date_field("removed_on"),
        ),
    )
)
