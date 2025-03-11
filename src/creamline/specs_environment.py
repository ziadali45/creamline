"""Environment declarations: waste streams, collections, effluent."""

from creamline.declarations import (
    UTILITIES,
    boolean,
    choice,
    count,
    date_field,
    grams,
    integer,
    ml,
    ref,
    text,
)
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

REFRIGERANT_EVENT = area.declare(
    "refrigerant_event",
    text("system_name", required=True, help="cold store or chiller serviced"),
    choice("refrigerant", "r404a", "r448a", "r449a", "co2", "ammonia", required=True),
    date_field("serviced_on", required=True, help="date the system was serviced"),
    grams("added_grams", minimum=0, default=0, help="refrigerant charged into the system"),
    grams("recovered_grams", minimum=0, default=0, help="refrigerant recovered from it"),
    boolean("leak_found", default=0, help="whether a leak was found and repaired"),
    text("engineer", help="who carried out the service"),
    flow="recorded>void",
    summary="One refrigerant service visit. Net added gas is the "
    "leakage proxy, converted to CO2e with each gas's warming "
    "potential; a visit that moves no gas and finds no leak is "
    "still a record, but moving gas both ways is refused.",
)

WATER_METER_READING = area.declare(
    "water_meter_reading",
    text("meter", required=True, help="which water meter was read"),
    date_field("read_on", required=True, help="date the meter was read"),
    ml("reading_ml", required=True, minimum=0, help="cumulative meter reading"),
    boolean("estimated", default=0, help="whether the reading was estimated"),
    flow="recorded>void",
    summary="One cumulative water meter reading. Readings for a "
    "meter never go backwards and never repeat a date; usage is "
    "the difference between readings, never a stated figure.",
)

CHEMICAL_SPILL = area.declare(
    "chemical_spill",
    date_field("occurred_on", required=True, help="date the spill happened"),
    text("substance", required=True, help="what was spilled"),
    ml("volume_ml", required=True, minimum=1, help="volume spilled in millilitres"),
    text("location", required=True, help="where in the creamery it happened"),
    boolean("reached_drain", default=0, help="whether any reached a drain"),
    boolean("authority_notified", default=0, help="whether the regulator was told"),
    integer("cleanup_cost_cents", minimum=0, default=0, help="cost of cleaning it up"),
    flow="reported>contained; contained>closed",
    summary="One chemical spill from report to closure. A spill "
    "that reached a drain cannot close until the authority has "
    "been notified, and closure needs a cleanup cost or a stated "
    "zero with containment recorded first.",
)

EFFLUENT_DISCHARGE = area.declare(
    "effluent_discharge",
    date_field("discharged_on", required=True, help="date of this discharge"),
    ml("volume_ml", required=True, minimum=1, help="volume discharged that day"),
    count("bod_mg_per_litre", minimum=0, help="biochemical oxygen demand result"),
    count("cod_mg_per_litre", minimum=0, help="chemical oxygen demand result"),
    count("suspended_solids_mg_per_litre", minimum=0, help="suspended solids result"),
    count("ph_centi", minimum=0, maximum=1400, help="pH in centi-units, 700 is neutral"),
    flow="recorded>void",
    summary="One day's effluent discharge with lab results. Loads "
    "are volume times concentration in exact grams, and consent "
    "compliance reuses the sample bands plus a solids limit.",
)


DISCHARGE_CONSENT = area.declare(
    "discharge_consent",
    choice(
        "parameter",
        "bod",
        "cod",
        "suspended_solids",
        "ammonia",
        "ph",
        "daily_volume",
        required=True,
    ),
    count("limit_max", required=True, minimum=1, help="upper consent limit"),
    count("limit_min", minimum=0, help="lower consent limit, pH band only"),
    choice("unit", "mg_per_litre", "centi_ph", "ml_per_day", required=True),
    date_field("valid_from", required=True, help="consent start date"),
    date_field("valid_to", required=True, help="consent expiry date"),
    text("authority", help="regulator issuing the consent"),
    flow="active>suspended|revoked; suspended>active|revoked",
    summary="One discharge consent limit for one parameter. A "
    "parameter holds one active consent, pH states both band "
    "edges, and results sampled outside the validity window "
    "cannot claim this consent.",
)

CONSENT_RESULT = area.declare(
    "consent_result",
    ref("consent", "discharge_consent", required=True, help="consent the result tests"),
    date_field("sampled_on", required=True, help="date the sample was taken"),
    count("measured_value", required=True, minimum=0, help="lab result in consent units"),
    text("laboratory", help="lab that ran the sample"),
    flow="recorded>void",
    summary="One lab result against one consent limit. Sampling "
    "must fall inside consent validity; compliance reporting "
    "names breaches and headroom against the limit, never a "
    "stated verdict on the result itself.",
)

WATER_BALANCE = area.declare(
    "water_balance",
    text("period", required=True, help="YYYY-MM period balanced"),
    ml("intake_ml", required=True, minimum=0, help="mains and borehole intake"),
    ml("process_ml", required=True, minimum=0, help="water into product and rinses"),
    ml("cip_ml", required=True, minimum=0, help="cleaning-in-place water"),
    ml("domestic_ml", required=True, minimum=0, help="domestic and amenities water"),
    ml("effluent_ml", required=True, minimum=0, help="discharged effluent volume"),
    ml("unaccounted_ml", required=True, help="intake less every accounted use"),
    flow="recorded>void",
    summary="One month's water balance. Intake is process, CIP, "
    "domestic, and effluent plus the unaccounted remainder "
    "exactly; one live balance per period, and the unaccounted "
    "share is the leak signal nobody can average away.",
)

UTILITY_BILL = area.declare(
    "utility_bill",
    ref("contract", "energy_contract", required=True, help="supply contract billed"),
    text("period", required=True, help="YYYY-MM period billed"),
    count("units", required=True, minimum=0, help="units billed"),
    integer("billed_cents", required=True, minimum=0, help="invoice total"),
    flow="received>verified|disputed; disputed>verified",
    summary="One supplier bill against an energy contract. "
    "Expected cost is units at the contract unit price plus the "
    "standing charge for the period's days; a bill verifies "
    "only inside tolerance, otherwise it is disputed first.",
)

DEMAND_PEAK = area.declare(
    "demand_peak",
    choice("utility", *UTILITIES, required=True),
    date_field("occurred_on", required=True, help="date of the peak"),
    count("peak_units", required=True, minimum=1, help="peak demand in utility units"),
    count("duration_minutes", required=True, minimum=1, help="how long the peak held"),
    text("cause", help="what drove the peak"),
    flow="recorded>void",
    summary="One day's peak demand for one utility. One peak per "
    "utility per day; reporting ranks peaks and totals peak "
    "minutes so capacity charges can be challenged with dates.",
)
