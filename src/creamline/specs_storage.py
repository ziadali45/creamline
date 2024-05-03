"""Storage declarations: silos, transfers, pasteurisation, cultures."""

from creamline.declarations import (
    REGISTRY,
    Entity,
    choice,
    count,
    date_field,
    mdeg,
    ml,
    ref,
    text,
)

REGISTRY.group("storage", "silos, pasteurisation, cultures, rennet")

REGISTRY.add(
    Entity(
        name="silo",
        group="storage",
        summary="A milk storage silo with exact capacity and current "
        "level in millilitres. Balances move only through recorded "
        "transfers and fills, inside the same transaction.",
        fields=(
            text("name", required=True),
            ml("capacity_ml", required=True, minimum=1),
            ml("current_ml", minimum=0, default=0),
            choice(
                "contents",
                ("empty", "raw_milk", "pasteurised_milk", "cream", "whey", "skim"),
                default="empty",
            ),
            text("location"),
        ),
        states=("active", "cleaning", "maintenance", "archived"),
        initial="active",
        transitions=(
            ("active", ("cleaning", "maintenance", "archived")),
            ("cleaning", ("active", "maintenance")),
            ("maintenance", ("active", "archived")),
            ("archived", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="silo_transfer",
        group="storage",
        summary="A recorded movement of milk: intake into a silo, or "
        "silo to silo. The ledger behind every silo balance.",
        fields=(
            ref("from_silo", "silo"),
            ref("to_silo", "silo", required=True),
            ref("intake", "milk_intake"),
            ml("volume_ml", required=True, minimum=1),
            date_field("transferred_on", required=True),
            text("note"),
        ),
        states=("planned", "completed", "cancelled"),
        initial="planned",
        transitions=(
            ("planned", ("completed", "cancelled")),
            ("completed", ()),
            ("cancelled", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="pasteurisation_run",
        group="storage",
        summary="One pasteurisation run. Completion is refused unless "
        "the recorded temperature and hold time meet the method's "
        "legal minimum; a failed run is diverted, never relabelled.",
        fields=(
            ref("silo", "silo", required=True),
            date_field("run_on", required=True),
            choice("method", ("htst", "batch", "thermisation"), default="htst"),
            mdeg("temperature_mdeg", required=True, minimum=0, maximum=150000),
            count("hold_seconds", required=True, minimum=0),
            ml("volume_ml", required=True, minimum=1),
            text("operator_note"),
        ),
        states=("planned", "running", "completed", "diverted", "failed"),
        initial="planned",
        transitions=(
            ("planned", ("running", "failed")),
            ("running", ("completed", "diverted", "failed")),
            ("completed", ()),
            ("diverted", ()),
            ("failed", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="starter_culture",
        group="storage",
        summary="A starter culture lot with dose count and expiry. "
        "Expired cultures cannot be dosed into a vat.",
        fields=(
            text("name", required=True),
            text("supplier_name"),
            date_field("received_on", required=True),
            date_field("expires_on", required=True),
            count("doses", minimum=0, default=0),
            mdeg("storage_temperature_mdeg", minimum=-30000, maximum=30000),
            text("strain"),
        ),
        states=("active", "expired", "used_up", "archived"),
        initial="active",
        transitions=(
            ("active", ("expired", "used_up", "archived")),
            ("expired", ("archived",)),
            ("used_up", ("archived",)),
            ("archived", ()),
        ),
    )
)

REGISTRY.add(
    Entity(
        name="rennet_lot",
        group="storage",
        summary="A rennet lot with strength and remaining volume.",
        fields=(
            text("name", required=True),
            count("strength_imcu", minimum=0, default=0),
            date_field("received_on", required=True),
            date_field("expires_on", required=True),
            ml("remaining_ml", minimum=0, default=0),
            text("source"),
        ),
        states=("active", "expired", "used_up", "archived"),
        initial="active",
        transitions=(
            ("active", ("expired", "used_up", "archived")),
            ("expired", ("archived",)),
            ("used_up", ("archived",)),
            ("archived", ()),
        ),
    )
)
