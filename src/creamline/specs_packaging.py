"""Packaging declarations: runs, labels, finished lots, pallets."""

from creamline.declarations import (
    choice,
    count,
    date_field,
    grams,
    integer,
    ref,
    text,
)
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("packaging", "packaging, labelling, finished lots, pallets")

area.add(
    entity(
        "packaging_run",
        summary="One packing run turning cut cheese into saleable units "
        "with a shelf life. Finished lots inherit expiry from the run.",
        flow="planned>packing|abandoned; packing>completed|abandoned",
        fields=(
            text("product_name", required=True),
            ref("wheel", "cheese_wheel"),
            ref("cut", "wheel_cut"),
            date_field("packed_on", required=True),
            count("units", required=True, minimum=1),
            grams("unit_weight_grams", required=True, minimum=1),
            count("shelf_life_days", required=True, minimum=1),
        ),
    )
)

area.add(
    entity(
        "label_batch",
        summary="Labels printed for a run. Print count may exceed units "
        "by at most five percent for spoilage; more is a miscount.",
        flow="printed>applied|void; applied>void",
        fields=(
            ref("run", "packaging_run", required=True),
            count("label_count", required=True, minimum=1),
            date_field("printed_on", required=True),
            text("template"),
        ),
    )
)

area.add(
    entity(
        "finished_lot",
        summary="A saleable lot with expiry and exact unit price in "
        "cents. Sales allocate first-expired-first-out across lots.",
        flow="available>reserved|shipped|expired|recalled; "
        "reserved>available|shipped|recalled; shipped>recalled; "
        "expired>recalled",
        fields=(
            ref("run", "packaging_run", required=True),
            text("product_name", required=True),
            count("units", required=True, minimum=0),
            grams("unit_weight_grams", required=True, minimum=1),
            date_field("packed_on", required=True),
            date_field("expires_on", required=True),
            integer("unit_price_cents", required=True, minimum=0),
            choice(
                "channel", ("wholesale", "retail", "market", "subscription"), default="wholesale"
            ),
        ),
    )
)

area.add(
    entity(
        "pallet",
        summary="Units of one lot stored on a pallet at a location. "
        "Pallet units across a lot cannot exceed the lot.",
        flow="stored>shipped|archived; shipped>archived",
        fields=(
            ref("lot", "finished_lot", required=True),
            text("location", required=True),
            count("units", required=True, minimum=1),
        ),
    )
)
