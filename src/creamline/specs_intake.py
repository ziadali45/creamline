"""Intake declarations: milk loads, quality tests, rejection notices."""

from creamline.declarations import (
    REGISTRY,
    Entity,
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

REGISTRY.group("intake", "milk intake, quality testing, rejection")

REGISTRY.add(
    Entity(
        name="milk_intake",
        group="intake",
        summary="One tanker load of raw milk. Acceptance is a domain "
        "decision: temperature, antibiotic screen, somatic cell and "
        "bacterial counts, and an active supplier are all checked at "
        "the transition, never silently corrected.",
        fields=(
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
        states=("received", "accepted", "rejected", "processed", "archived"),
        initial="received",
        transitions=(
            ("received", ("accepted", "rejected")),
            ("accepted", ("processed",)),
            ("rejected", ("archived",)),
            ("processed", ("archived",)),
            ("archived", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="intake_test",
        group="intake",
        summary="One laboratory result against an intake load. "
        "Verification is an approval state: a second actor verifies.",
        fields=(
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
        states=("recorded", "verified", "void"),
        initial="recorded",
        transitions=(
            ("recorded", ("verified", "void")),
            ("verified", ("void",)),
            ("void", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="rejection_notice",
        group="intake",
        summary="The formal notice behind a rejected load: reason, "
        "notification date, and disposition of the milk.",
        fields=(
            ref("intake", "milk_intake", required=True),
            text("reason", required=True),
            date_field("notified_on", required=True),
            choice(
                "disposition",
                ("returned", "destroyed", "animal_feed", "held"),
                default="held",
            ),
        ),
        states=("issued", "acknowledged", "closed"),
        initial="issued",
        transitions=(
            ("issued", ("acknowledged", "closed")),
            ("acknowledged", ("closed",)),
            ("closed", ()),
        ),
    )
)
