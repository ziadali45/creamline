"""Intake declarations: milk loads, quality tests, rejection notices."""

from creamline.declarations import (
    boolean,
    bp,
    choice,
    count,
    date_field,
    mdeg,
    ml,
    ref,
    text,
)
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("intake", "milk intake, quality testing, rejection")

area.add(
    entity(
        "milk_intake",
        (
            ref("supplier", "supplier", required=True),
            date_field("received_on", required=True),
            ml("volume_ml", required=True, minimum=1),
            mdeg("temperature_mdeg", required=True, minimum=-5000, maximum=40000),
            bp("fat_bp", minimum=0, maximum=10000, default=0),
            bp("protein_bp", minimum=0, maximum=10000, default=0),
            count("somatic_cell_count", minimum=0, default=0),
            count("bacterial_count", minimum=0, default=0),
            choice("antibiotic", ("pending", "negative", "positive"), default="pending"),
            text("tanker"),
            text("seal_number"),
        ),
        flow="received>accepted|rejected; accepted>processed; "
        "rejected>archived; processed>archived",
        summary="One tanker load of raw milk. Acceptance is a domain "
        "decision: temperature, antibiotic screen, somatic cell and "
        "bacterial counts, and an active supplier are all checked at "
        "the transition, never silently corrected.",
    )
)

area.add(
    entity(
        "intake_test",
        (
            ref("intake", "milk_intake", required=True),
            date_field("tested_on", required=True),
            choice(
                "test_type",
                (
                    "fat",
                    "protein",
                    "somatic_cell",
                    "bacterial",
                    "antibiotic",
                    "temperature",
                    "freezing_point",
                ),
                required=True,
            ),
            count("result_value", minimum=0, default=0),
            text("unit"),
            boolean("passed", default=0),
            text("method"),
        ),
        flow="recorded>verified|void; verified>void",
        summary="One laboratory result against an intake load. "
        "Verification is an approval state: a second actor verifies.",
    )
)

area.add(
    entity(
        "rejection_notice",
        (
            ref("intake", "milk_intake", required=True),
            text("reason", required=True),
            date_field("notified_on", required=True),
            choice(
                "disposition",
                ("returned", "destroyed", "animal_feed", "held"),
                default="held",
            ),
        ),
        flow="issued>acknowledged|closed; acknowledged>closed",
        summary="The formal notice behind a rejected load: reason, "
        "notification date, and disposition of the milk.",
    )
)
