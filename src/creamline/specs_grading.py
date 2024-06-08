"""Grading declarations: assessments, yield records, cuts, tastings."""

from creamline.declarations import (
    bp,
    choice,
    count,
    date_field,
    grams,
    ml,
    ref,
    text,
)
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("grading", "grading, yield accounting, cutting, tasting")

area.add(
    entity(
        "grade_assessment",
        summary="A scored assessment of one wheel. The recorded grade "
        "must match the score band: premium from 85, first from 70, "
        "second from 50, otherwise reject. Verification needs a second "
        "actor.",
        flow="draft>verified|void",
        fields=(
            ref("wheel", "cheese_wheel", required=True),
            date_field("assessed_on", required=True),
            count("appearance_score", required=True, minimum=0, maximum=100),
            count("texture_score", required=True, minimum=0, maximum=100),
            count("flavour_score", required=True, minimum=0, maximum=100),
            choice("grade", ("premium", "first", "second", "reject"), required=True),
            text("notes"),
        ),
    )
)

area.add(
    entity(
        "yield_record",
        summary="Measured yield for a batch: milk in, cheese and whey "
        "out. A stated yield must match the exact ratio.",
        flow="recorded>verified|void",
        fields=(
            ref("batch", "vat_batch", required=True),
            date_field("recorded_on", required=True),
            ml("milk_volume_ml", required=True, minimum=1),
            grams("cheese_grams", required=True, minimum=0),
            ml("whey_ml", minimum=0, default=0),
            bp("yield_bp", minimum=0, maximum=10000, default=0),
        ),
    )
)

area.add(
    entity(
        "wheel_cut",
        summary="A wheel cut into pieces: piece count, saleable mass, "
        "and waste. Saleable plus waste cannot exceed the wheel.",
        flow="recorded>void",
        fields=(
            ref("wheel", "cheese_wheel", required=True),
            date_field("cut_on", required=True),
            count("pieces", required=True, minimum=1),
            grams("total_grams", required=True, minimum=1),
            grams("waste_grams", minimum=0, default=0),
        ),
    )
)

area.add(
    entity(
        "sample_tasting",
        summary="A tasting sample scored by a named taster, with defects recorded in plain terms.",
        flow="recorded>void",
        fields=(
            ref("wheel", "cheese_wheel", required=True),
            date_field("tasted_on", required=True),
            text("taster", required=True),
            count("score", required=True, minimum=0, maximum=100),
            text("defects"),
            text("notes"),
        ),
    )
)
