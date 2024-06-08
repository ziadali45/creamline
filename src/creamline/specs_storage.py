"""Storage declarations: silos, transfers, pasteurisation, cultures."""

from creamline.declarations import (
    choice,
    count,
    date_field,
    mdeg,
    ml,
    ref,
    text,
)
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("storage", "silos, pasteurisation, cultures, rennet")

area.add(
    entity(
        "silo",
        summary="A milk storage silo with exact capacity and current "
        "level in millilitres. Balances move only through recorded "
        "transfers and fills, inside the same transaction.",
        flow=(
            "active>cleaning|maintenance|archived; cleaning>active|maintenance; "
            "maintenance>active|archived"
        ),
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
    )
)

area.add(
    entity(
        "silo_transfer",
        summary="A recorded movement of milk: intake into a silo, or "
        "silo to silo. The ledger behind every silo balance.",
        flow="planned>completed|cancelled",
        fields=(
            ref("from_silo", "silo"),
            ref("to_silo", "silo", required=True),
            ref("intake", "milk_intake"),
            ml("volume_ml", required=True, minimum=1),
            date_field("transferred_on", required=True),
            text("note"),
        ),
    )
)

area.add(
    entity(
        "pasteurisation_run",
        summary="One pasteurisation run. Completion is refused unless "
        "the recorded temperature and hold time meet the method's "
        "legal minimum; a failed run is diverted, never relabelled.",
        flow="planned>running|failed; running>completed|diverted|failed",
        fields=(
            ref("silo", "silo", required=True),
            date_field("run_on", required=True),
            choice("method", ("htst", "batch", "thermisation"), default="htst"),
            mdeg("temperature_mdeg", required=True, minimum=0, maximum=150000),
            count("hold_seconds", required=True, minimum=0),
            ml("volume_ml", required=True, minimum=1),
            text("operator_note"),
        ),
    )
)

area.add(
    entity(
        "starter_culture",
        summary="A starter culture lot with dose count and expiry. "
        "Expired cultures cannot be dosed into a vat.",
        flow="active>expired|used_up|archived; expired>archived; used_up>archived",
        fields=(
            text("name", required=True),
            text("supplier_name"),
            date_field("received_on", required=True),
            date_field("expires_on", required=True),
            count("doses", minimum=0, default=0),
            mdeg("storage_temperature_mdeg", minimum=-30000, maximum=30000),
            text("strain"),
        ),
    )
)

area.add(
    entity(
        "rennet_lot",
        summary="A rennet lot with strength and remaining volume.",
        flow="active>expired|used_up|archived; expired>archived; used_up>archived",
        fields=(
            text("name", required=True),
            count("strength_imcu", minimum=0, default=0),
            date_field("received_on", required=True),
            date_field("expires_on", required=True),
            ml("remaining_ml", minimum=0, default=0),
            text("source"),
        ),
    )
)
