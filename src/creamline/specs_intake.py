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
from creamline.registry import REGISTRY

area = REGISTRY.area("intake", "milk intake, quality testing, rejection")

MILK_INTAKE = area.declare(
    "milk_intake",
    ref("supplier", "supplier", required=True, help="supplier for this milk intake"),
    date_field("received_on", required=True, help="date this milk intake was received"),
    ml("volume_ml", required=True, minimum=1, help="volume ml of this milk intake"),
    mdeg("temperature_mdeg", required=True, minimum=-5000, maximum=40000),
    bp("fat_bp", minimum=0, maximum=10000, default=0),
    bp("protein_bp", minimum=0, maximum=10000, default=0),
    count("somatic_cell_count", minimum=0, default=0),
    count("bacterial_count", minimum=0, default=0),
    choice("antibiotic", "pending", "negative", "positive", default="pending"),
    text("tanker"),
    text("seal_number"),
    flow="received>accepted|rejected; accepted>processed; rejected>archived; processed>archived",
    summary="One tanker load of raw milk. Acceptance is a domain "
    "decision: temperature, antibiotic screen, somatic cell and "
    "bacterial counts, and an active supplier are all checked at "
    "the transition, never silently corrected.",
)

INTAKE_TEST = area.declare(
    "intake_test",
    ref("intake", "milk_intake", required=True, help="milk intake for this intake test"),
    date_field("tested_on", required=True, help="date this intake test was tested"),
    choice(
        "test_type",
        "fat",
        "protein",
        "somatic_cell",
        "bacterial",
        "antibiotic",
        "temperature",
        "freezing_point",
        required=True,
    ),
    count("result_value", minimum=0, default=0),
    text("unit", help="unit of this intake test"),
    boolean("passed", default=0, help="passed of this intake test"),
    text("method"),
    flow="recorded>verified|void; verified>void",
    summary="One laboratory result against an intake load. "
    "Verification is an approval state: a second actor verifies.",
)

REJECTION_NOTICE = area.declare(
    "rejection_notice",
    ref("intake", "milk_intake", required=True, help="milk intake for this rejection notice"),
    text("reason", required=True, help="reason of this rejection notice"),
    date_field("notified_on", required=True),
    choice("disposition", "returned", "destroyed", "animal_feed", "held", default="held"),
    flow="issued>acknowledged|closed; acknowledged>closed",
    summary="The formal notice behind a rejected load: reason, "
    "notification date, and disposition of the milk.",
)
