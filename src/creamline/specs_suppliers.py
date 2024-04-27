"""Supplier declarations: farms, supply contracts, delivery slots."""

from creamline.declarations import (
    REGISTRY,
    Entity,
    bp,
    integer,
    choice,
    count,
    date_field,
    ml,
    ref,
    text,
)

REGISTRY.group("suppliers", "milk suppliers, contracts, delivery slots")

REGISTRY.add(
    Entity(
        name="supplier",
        group="suppliers",
        summary="A farm or collection point supplying raw milk. Only "
        "active suppliers may deliver into intake.",
        fields=(
            text("name", required=True),
            text("region"),
            text("contact_email"),
            count("herd_size", minimum=0),
            count("distance_km", minimum=0),
            count("payment_terms_days", minimum=0, maximum=365, default=30),
            text("certification"),
        ),
        states=("prospect", "active", "suspended", "archived"),
        initial="prospect",
        transitions=(
            ("prospect", ("active", "archived")),
            ("active", ("suspended", "archived")),
            ("suspended", ("active", "archived")),
            ("archived", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="contract",
        group="suppliers",
        summary="A milk supply contract: base price per litre with fat "
        "and protein premiums in basis points over the base composition, "
        "and a committed volume window. Approval needs a second actor.",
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
        states=("draft", "approved", "active", "expired", "terminated"),
        initial="draft",
        transitions=(
            ("draft", ("approved", "terminated")),
            ("approved", ("active", "terminated")),
            ("active", ("expired", "terminated")),
            ("expired", ()),
            ("terminated", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="delivery_slot",
        group="suppliers",
        summary="A recurring weekly tanker window for one supplier. "
        "Windows for the same supplier and weekday must not overlap.",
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
        states=("active", "paused", "archived"),
        initial="active",
        transitions=(
            ("active", ("paused", "archived")),
            ("paused", ("active", "archived")),
            ("archived", ()),
        ),
    )
)
