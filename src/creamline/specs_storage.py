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
from creamline.registry import REGISTRY

area = REGISTRY.area("storage", "silos, pasteurisation, cultures, rennet")

SILO = area.declare(
    "silo",
    text("name", required=True, help="display name of the silo"),
    ml("capacity_ml", required=True, minimum=1, help="capacity ml of this silo"),
    ml("current_ml", minimum=0, default=0),
    choice(
        "contents",
        "empty",
        "raw_milk",
        "pasteurised_milk",
        "cream",
        "whey",
        "skim",
        default="empty",
    ),
    text("location", help="location of this silo"),
    flow="active>cleaning|maintenance|archived; cleaning>active|maintenance; "
    "maintenance>active|archived",
    summary="A milk storage silo with exact capacity and current "
    "level in millilitres. Balances move only through recorded "
    "transfers and fills, inside the same transaction.",
)

SILO_TRANSFER = area.declare(
    "silo_transfer",
    ref("from_silo", "silo"),
    ref("to_silo", "silo", required=True),
    ref("intake", "milk_intake"),
    ml("volume_ml", required=True, minimum=1, help="volume ml of this silo transfer"),
    date_field("transferred_on", required=True),
    text("note", help="note of this silo transfer"),
    flow="planned>completed|cancelled",
    summary="A recorded movement of milk: intake into a silo, or "
    "silo to silo. The ledger behind every silo balance.",
)

PASTEURISATION_RUN = area.declare(
    "pasteurisation_run",
    ref("silo", "silo", required=True, help="silo for this pasteurisation run"),
    date_field("run_on", required=True, help="run on of this pasteurisation run"),
    choice("method", "htst", "batch", "thermisation", default="htst"),
    mdeg("temperature_mdeg", required=True, minimum=0, maximum=150000),
    count("hold_seconds", required=True, minimum=0),
    ml("volume_ml", required=True, minimum=1, help="volume ml of this pasteurisation run"),
    text("operator_note"),
    flow="planned>running|failed; running>completed|diverted|failed",
    summary="One pasteurisation run. Completion is refused unless "
    "the recorded temperature and hold time meet the method's "
    "legal minimum; a failed run is diverted, never relabelled.",
)

STARTER_CULTURE = area.declare(
    "starter_culture",
    text("name", required=True, help="display name of the starter culture"),
    text("supplier_name", help="supplier name of this starter culture"),
    date_field("received_on", required=True, help="date this starter culture was received"),
    date_field("expires_on", required=True, help="expires on of this starter culture"),
    count("doses", minimum=0, default=0),
    mdeg("storage_temperature_mdeg", minimum=-30000, maximum=30000),
    text("strain"),
    flow="active>expired|used_up|archived; expired>archived; used_up>archived",
    summary="A starter culture lot with dose count and expiry. "
    "Expired cultures cannot be dosed into a vat.",
)

RENNET_LOT = area.declare(
    "rennet_lot",
    text("name", required=True, help="display name of the rennet lot"),
    count("strength_imcu", minimum=0, default=0),
    date_field("received_on", required=True, help="date this rennet lot was received"),
    date_field("expires_on", required=True, help="expires on of this rennet lot"),
    ml("remaining_ml", minimum=0, default=0),
    text("source"),
    flow="active>expired|used_up|archived; expired>archived; used_up>archived",
    summary="A rennet lot with strength and remaining volume.",
)

CULTURE_PROPAGATION = area.declare(
    "culture_propagation",
    ref("parent", "starter_culture", required=True),
    text("child_code", required=True),
    date_field("propagated_on", required=True),
    count("doses_produced", required=True, minimum=1),
    date_field("child_expires_on", required=True),
    flow="recorded>void",
    summary="One mother-culture propagation: a dose of an active, "
    "unexpired parent culture grows a child lot with its own "
    "doses and expiry, created in the same transaction. "
    "Voiding archives the child lot.",
)
