"""Vat declarations: cheese vats, batches, make sheets, doses."""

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
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("vats", "cheese vats, make sheets, culture dosing, yield")

area.add(
    entity(
        "cheese_vat",
        (
            text("name", required=True),
            ml("capacity_ml", required=True, minimum=1),
            text("location"),
        ),
        flow="active>maintenance|archived; maintenance>active|archived",
        summary="A cheese-making vat with exact capacity.",
    )
)

area.add(
    entity(
        "vat_batch",
        (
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
        flow="planned>filling|abandoned; filling>ripening|abandoned; "
        "ripening>cutting|abandoned; cutting>cooking|abandoned; "
        "cooking>draining|abandoned; draining>completed|abandoned",
        summary="One vat of milk becoming cheese. Expected yield in "
        "basis points of milk volume; actual cheese and whey are "
        "recorded at draining so variance is exact, not estimated.",
    )
)

area.add(
    entity(
        "make_sheet",
        (
            ref("batch", "vat_batch", required=True),
            text("maker", required=True),
            text("notes"),
        ),
        flow="draft>in_progress; in_progress>completed; completed>verified",
        summary="The make record for one batch. Verification is an "
        "approval state: a second actor signs the sheet.",
    )
)

area.add(
    entity(
        "make_step",
        (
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
        flow="pending>done|skipped",
        summary="One ordered step on a make sheet with planned and "
        "actual minutes, temperature, and pH in milli-units. Steps "
        "complete in sequence; skipping is explicit, never silent.",
    )
)

area.add(
    entity(
        "culture_dose",
        (
            ref("batch", "vat_batch", required=True),
            ref("culture", "starter_culture", required=True),
            count("doses", required=True, minimum=1),
            date_field("dosed_on", required=True),
        ),
        flow="recorded>void",
        summary="Starter culture dosed into a batch. The culture must "
        "be active and in date, with enough doses left; dosing "
        "decrements the lot in the same transaction.",
    )
)
