"""Moulding declarations: runs, press cycles, brine, immersions."""

from creamline.declarations import (
    REGISTRY,
    Entity,
    bp,
    count,
    date_field,
    grams,
    ml,
    ref,
    text,
)

REGISTRY.group("moulding", "moulding, pressing, brining")

REGISTRY.add(
    Entity(
        name="moulding_run",
        group="moulding",
        summary="Curd from one batch moulded into wheels. Count times "
        "target wheel weight must reconcile with the total mass, and "
        "the total cannot exceed the batch's actual cheese mass.",
        fields=(
            ref("batch", "vat_batch", required=True),
            date_field("moulded_on", required=True),
            count("mould_count", required=True, minimum=1),
            grams("wheel_weight_grams", required=True, minimum=1),
            grams("total_grams", required=True, minimum=1),
            text("mould_type"),
        ),
        states=("planned", "moulding", "pressing", "completed", "abandoned"),
        initial="planned",
        transitions=(
            ("planned", ("moulding", "abandoned")),
            ("moulding", ("pressing", "abandoned")),
            ("pressing", ("completed", "abandoned")),
            ("completed", ()),
            ("abandoned", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="press_cycle",
        group="moulding",
        summary="One ordered pressing cycle: pressure and minutes. "
        "Cycles complete in sequence like make steps.",
        fields=(
            ref("run", "moulding_run", required=True),
            count("sequence", required=True, minimum=1),
            count("pressure_kpa", required=True, minimum=0),
            count("minutes", required=True, minimum=0),
            count("actual_minutes", minimum=0, default=0),
        ),
        states=("pending", "done", "skipped"),
        initial="pending",
        transitions=(
            ("pending", ("done", "skipped")),
            ("done", ()),
            ("skipped", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="brine_batch",
        group="moulding",
        summary="A brine tank batch: salt concentration in basis "
        "points (2000 = 20%), volume, and a reuse limit. Each "
        "immersion consumes one reuse.",
        fields=(
            text("name", required=True),
            bp("concentration_bp", required=True, minimum=0, maximum=3000),
            ml("volume_ml", required=True, minimum=1),
            date_field("made_on", required=True),
            count("reuse_count", minimum=0, default=0),
            count("max_reuses", minimum=1, default=20),
        ),
        states=("active", "spent", "archived"),
        initial="active",
        transitions=(
            ("active", ("spent", "archived")),
            ("spent", ("archived",)),
            ("archived", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="brine_immersion",
        group="moulding",
        summary="Wheels from one moulding run immersed in brine for a "
        "planned number of hours. Brine must be active, in the "
        "concentration band, and inside its reuse limit.",
        fields=(
            ref("brine", "brine_batch", required=True),
            ref("run", "moulding_run", required=True),
            count("wheel_count", required=True, minimum=1),
            date_field("immersed_on", required=True),
            count("planned_hours", required=True, minimum=1),
            date_field("removed_on"),
        ),
        states=("immersed", "removed", "void"),
        initial="immersed",
        transitions=(
            ("immersed", ("removed", "void")),
            ("removed", ()),
            ("void", ()),
        ),
    )
)
