"""Supplier declarations: farms, supply contracts, delivery slots."""

from creamline.declarations import (
    bp,
    choice,
    count,
    date_field,
    integer,
    ml,
    ref,
    text,
)
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("suppliers", "milk suppliers, contracts, delivery slots")

area.add(
    entity(
        "supplier",
        summary="A farm or collection point supplying raw milk. Only "
        "active suppliers may deliver into intake.",
        flow="prospect>active|archived; active>suspended|archived; suspended>active|archived",
        fields=(
            text("name", required=True),
            text("region"),
            text("contact_email"),
            count("herd_size", minimum=0),
            count("distance_km", minimum=0),
            count("payment_terms_days", minimum=0, maximum=365, default=30),
            text("certification"),
        ),
    )
)

area.add(
    entity(
        "contract",
        summary="A milk supply contract: base price per litre with fat "
        "and protein premiums in basis points over the base composition, "
        "and a committed volume window. Approval needs a second actor.",
        flow="draft>approved|terminated; approved>active|terminated; active>expired|terminated",
        fields=(
            ref("supplier", "supplier", required=True),
            date_field("starts_on", required=True),
            date_field("ends_on", required=True),
            # *_cents fields are integer-kind: the CLI takes exact cents.
            integer("base_price_cents_per_litre", required=True, minimum=1),
            bp("base_fat_bp", minimum=0, maximum=10000, default=370),
            bp("base_protein_bp", minimum=0, maximum=10000, default=320),
            bp("fat_premium_bp", minimum=0, maximum=10000, default=0),
            bp("protein_premium_bp", minimum=0, maximum=10000, default=0),
            ml("min_volume_ml", minimum=0, default=0),
            ml("max_volume_ml", minimum=0, default=0),
        ),
    )
)

area.add(
    entity(
        "delivery_slot",
        summary="A recurring weekly tanker window for one supplier. "
        "Windows for the same supplier and weekday must not overlap.",
        flow="active>paused|archived; paused>active|archived",
        fields=(
            ref("supplier", "supplier", required=True),
            choice(
                "weekday",
                ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"),
                required=True,
            ),
            text("window_start", required=True),
            text("window_end", required=True),
            ml("capacity_ml", minimum=0, default=0),
        ),
    )
)
