"""Vat declarations: cheese vats, batches, make sheets, doses."""

from creamline.declarations import (
    REGISTRY,
    Entity,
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

REGISTRY.group("vats", "cheese vats, make sheets, culture dosing, yield")

REGISTRY.add(
    Entity(
        name="cheese_vat",
        group="vats",
        summary="A cheese-making vat with exact capacity.",
        fields=(
            text("name", required=True),
            ml("capacity_ml", required=True, minimum=1),
            text("location"),
        ),
        states=("active", "maintenance", "archived"),
        initial="active",
        transitions=(
            ("active", ("maintenance", "archived")),
            ("maintenance", ("active", "archived")),
            ("archived", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="vat_batch",
        group="vats",
        summary="One vat of milk becoming cheese. Expected yield in "
        "basis points of milk volume; actual cheese and whey are "
        "recorded at draining so variance is exact, not estimated.",
        fields=(
            ref("vat", "cheese_vat", required=True),
            text("cheese_style", required=True),
            date_field("started_on", required=True),
            ml("milk_volume_ml", required=True, minimum=1),
            bp("milk_fat_bp", minimum=0, maximum=10000, default=0),
            bp("milk_protein_bp", minimum=0, maximum=10000, default=0),
            bp("expected_yield_bp", minimum=0, maximum=10000, default=1000),
            grams("actual_cheese_grams", minimum=0, default=0),
            ml("whey_ml", minimum=0, default=0),
            ref("source_silo", "silo"),
        ),
        states=(
            "planned",
            "filling",
            "ripening",
            "cutting",
            "cooking",
            "draining",
            "completed",
            "abandoned",
        ),
        initial="planned",
        transitions=(
            ("planned", ("filling", "abandoned")),
            ("filling", ("ripening", "abandoned")),
            ("ripening", ("cutting", "abandoned")),
            ("cutting", ("cooking", "abandoned")),
            ("cooking", ("draining", "abandoned")),
            ("draining", ("completed", "abandoned")),
            ("completed", ()),
            ("abandoned", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="make_sheet",
        group="vats",
        summary="The make record for one batch. Verification is an "
        "approval state: a second actor signs the sheet.",
        fields=(
            ref("batch", "vat_batch", required=True),
            text("maker", required=True),
            text("notes"),
        ),
        states=("draft", "in_progress", "completed", "verified"),
        initial="draft",
        transitions=(
            ("draft", ("in_progress",)),
            ("in_progress", ("completed",)),
            ("completed", ("verified",)),
            ("verified", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="make_step",
        group="vats",
        summary="One ordered step on a make sheet with planned and "
        "actual minutes, temperature, and pH in milli-units. Steps "
        "complete in sequence; skipping is explicit, never silent.",
        fields=(
            ref("sheet", "make_sheet", required=True),
            choice(
                "step_name",
                ("fill", "culture", "rennet", "cut", "cook", "drain", "mould", "press", "brine"),
                required=True,
            ),
            count("sequence", required=True, minimum=1),
            count("planned_minutes", minimum=0, default=0),
            count("actual_minutes", minimum=0, default=0),
            mdeg("temperature_mdeg", minimum=-5000, maximum=100000),
            count("ph_milli", minimum=0, maximum=14000),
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
        name="culture_dose",
        group="vats",
        summary="Starter culture dosed into a batch. The culture must "
        "be active and in date, with enough doses left; dosing "
        "decrements the lot in the same transaction.",
        fields=(
            ref("batch", "vat_batch", required=True),
            ref("culture", "starter_culture", required=True),
            count("doses", required=True, minimum=1),
            date_field("dosed_on", required=True),
        ),
        states=("recorded", "void"),
        initial="recorded",
        transitions=(
            ("recorded", ("void",)),
            ("void", ()),
        ),
    )
)
