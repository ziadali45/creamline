"""Environment declarations: waste streams, collections, effluent."""

from creamline.declarations import choice, count, date_field, grams, integer, ml, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("environment", "waste streams and collections, effluent discharge samples")

WASTE_STREAM = area.declare(
    "waste_stream",
    text("name", required=True, help="display name of the waste stream"),
    choice(
        "destination",
        "recycling",
        "composting",
        "animal_feed",
        "landfill",
        "hazardous",
        required=True,
    ),
    text("contractor"),
    summary="One waste stream leaving the creamery, classified by "
    "destination so diversion from landfill is measured, not claimed.",
)

WASTE_COLLECTION = area.declare(
    "waste_collection",
    ref("stream", "waste_stream", required=True),
    date_field("collected_on", required=True, help="date this waste collection was collected"),
    grams("weight_grams", required=True, minimum=1, help="weight grams of this waste collection"),
    integer("cost_cents", minimum=0, default=0, help="cost cents of this waste collection"),
    text("transfer_note"),
    flow="recorded>void",
    summary="One weighed collection of a waste stream with its "
    "transfer note reference and disposal cost.",
)

EFFLUENT_SAMPLE = area.declare(
    "effluent_sample",
    date_field("sampled_on", required=True, help="sampled on of this effluent sample"),
    ml("discharge_ml", required=True, minimum=0),
    count("bod_mg_per_litre", minimum=0),
    count("cod_mg_per_litre", minimum=0),
    count("ph_centi", minimum=0, maximum=1400, help="ph centi of this effluent sample"),
    text("corrective_action", help="corrective action of this effluent sample"),
    flow="recorded>void",
    summary="One effluent discharge sample. Breaching the consent "
    "bands for BOD, COD, or pH requires a corrective action on "
    "the sample itself.",
)

CARBON_RECORD = area.declare(
    "carbon_record",
    text("period", required=True, help="period of this carbon record"),
    choice("scope", "scope_1", "scope_2", "scope_3", required=True),
    choice(
        "source",
        "gas",
        "electricity",
        "diesel",
        "refrigerant",
        "milk_supply",
        "packaging",
        "transport",
        "other",
        required=True,
    ),
    count("kg_co2e", required=True, minimum=0),
    flow="recorded>void",
    summary="One greenhouse-gas line for a YYYY-MM period by "
    "scope and source, whole kilograms CO2e. Intensity divides "
    "period emissions by cheese produced in the period from "
    "yield records, never by a stated figure.",
)
