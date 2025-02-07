"""Distribution declarations: cold stores, vehicles, runs, shipments."""

from creamline.declarations import (
    boolean,
    bp,
    choice,
    count,
    date_field,
    grams,
    integer,
    mdeg,
    ml,
    ref,
    text,
)
from creamline.registry import REGISTRY

area = REGISTRY.area(
    "distribution", "cold stores, temperature logs, vehicles, delivery runs, shipments"
)

COLD_STORE = area.declare(
    "cold_store",
    text("name", required=True, help="display name of the cold store"),
    text("location", help="location of this cold store"),
    count("capacity_pallets", minimum=0, default=0),
    mdeg("target_mdeg", minimum=-30000, maximum=15000, default=4000),
    flow="active>maintenance|archived; maintenance>active|archived",
    summary="A finished-goods cold store with a target temperature. "
    "Temperature logs attach here; excursions above 8.000 C need a "
    "corrective action on the log itself.",
)

TEMPERATURE_LOG = area.declare(
    "temperature_log",
    ref("cold_store", "cold_store", required=True, help="cold store for this temperature log"),
    date_field("logged_on", required=True, help="date this temperature log was logged"),
    mdeg("temperature_mdeg", required=True, minimum=-30000, maximum=40000),
    text("logger"),
    text("corrective_action", help="corrective action of this temperature log"),
    flow="recorded>void",
    summary="One cold-store temperature reading. A reading above "
    "8.000 C is an excursion and is refused without a corrective "
    "action, so the record can never silently hide a warm store.",
)

VEHICLE = area.declare(
    "vehicle",
    text("registration", required=True, unique=True),
    choice("kind", "refrigerated_van", "refrigerated_truck", "cargo_bike", required=True),
    grams("capacity_grams", minimum=0, default=0),
    flow="active>maintenance|retired; maintenance>active|retired",
    summary="One delivery vehicle. Delivery runs attach here; a "
    "vehicle in maintenance or retired cannot take a new run.",
)

DELIVERY_RUN = area.declare(
    "delivery_run",
    ref("vehicle", "vehicle", required=True, help="vehicle for this delivery run"),
    date_field("run_on", required=True, help="run on of this delivery run"),
    text("driver", required=True, help="driver of this delivery run"),
    text("route_name"),
    text("departed_at"),
    text("returned_at"),
    mdeg("return_temperature_mdeg", minimum=-30000, maximum=40000),
    flow="planned>departed|cancelled; departed>returned",
    summary="One delivery round. Returning requires the load-space "
    "temperature on return, the cold-chain proof for the round.",
)

SHIPMENT = area.declare(
    "shipment",
    ref("delivery_run", "delivery_run", required=True, help="delivery run for this shipment"),
    ref("customer", "customer", required=True, help="customer for this shipment"),
    ref("finished_lot", "finished_lot", required=True, help="finished lot for this shipment"),
    count("units", required=True, minimum=1, help="units covered by this shipment"),
    date_field("delivered_on"),
    flow="loaded>delivered|returned",
    summary="Units of one finished lot carried on one run to one "
    "customer. Units may not exceed the lot's recorded quantity.",
)

ROUTE_STOP = area.declare(
    "route_stop",
    ref("delivery_run", "delivery_run", required=True, help="delivery run for this route stop"),
    ref("customer", "customer", required=True, help="customer for this route stop"),
    count("sequence", required=True, minimum=1, help="sequence of this route stop"),
    count("planned_units", required=True, minimum=1),
    count("delivered_units", minimum=0, default=0),
    text("arrived_at"),
    flow="pending>delivered|skipped",
    summary="One customer stop on a delivery run, in route order. "
    "Sequence is unique among live stops on the run; delivered "
    "units may not exceed planned units for the stop.",
)


TEMPERATURE_EXCURSION = area.declare(
    "temperature_excursion",
    ref("cold_store", "cold_store", required=True, help="temperature excursion cold store"),
    date_field("started_on", required=True, help="date this temperature excursion was started"),
    text("started_at", required=True, help="started at of this temperature excursion"),
    date_field("ended_on", help="ended on of this temperature excursion"),
    text("ended_at", help="ended at of this temperature excursion"),
    mdeg("peak_mdeg", required=True, minimum=-30000, maximum=40000),
    count("units_affected", minimum=0, default=0, help="temperature excursion units affected"),
    choice(
        "disposition",
        "pending_assessment",
        "released",
        "quarantined",
        "discarded",
        required=True,
        default="pending_assessment",
    ),
    text("assessed_by"),
    flow="open>assessed|void",
    summary="One cold-store excursion above 8.000 C, from start to "
    "end with its peak. Assessment records a disposition for the "
    "affected units and needs an assessor other than the person "
    "who opened the excursion.",
)

VEHICLE_PRECHECK = area.declare(
    "vehicle_precheck",
    ref("vehicle", "vehicle", required=True, help="vehicle for this vehicle precheck"),
    date_field("checked_on", required=True),
    text("driver", required=True, help="driver of this vehicle precheck"),
    bp("fuel_bp", minimum=0, maximum=10000),
    boolean("tyres_ok", default=1),
    boolean("lights_ok", default=1),
    boolean("refrigeration_ok", default=1),
    mdeg("load_space_mdeg", minimum=-30000, maximum=40000),
    text("defects", help="defects of this vehicle precheck"),
    flow="recorded>void",
    summary="One pre-departure vehicle check. Any failed item "
    "requires the defects to be written down, so a failed check "
    "can never read as a clean one with a flag flipped.",
)

DELIVERY_EXCEPTION = area.declare(
    "delivery_exception",
    ref("delivery_run", "delivery_run", required=True, help="delivery exception delivery run"),
    ref("customer", "customer", required=True, help="customer for this delivery exception"),
    choice(
        "exception_type",
        "late",
        "damaged",
        "refused",
        "short",
        "wrong_address",
        "temperature",
        required=True,
    ),
    date_field("reported_on", required=True),
    count("units_affected", minimum=0, default=0, help="units affected of this delivery exception"),
    integer("credit_cents", minimum=0, default=0),
    text("resolution"),
    flow="open>resolved|void",
    summary="One delivery problem on a run for one customer, with "
    "affected units and any credit given. Affected units may not "
    "exceed what the run carried for that customer when shipments "
    "record it.",
)

FUEL_PURCHASE = area.declare(
    "fuel_purchase",
    ref("vehicle", "vehicle", required=True, help="vehicle for this fuel purchase"),
    date_field("purchased_on", required=True),
    ml("litres_ml", required=True, minimum=1),
    integer("cost_cents", required=True, minimum=0, help="cost cents of this fuel purchase"),
    count("odometer_km", required=True, minimum=0),
    text("station"),
    flow="recorded>void",
    summary="One fuel purchase with the odometer reading. Readings "
    "may not go backwards for a vehicle, so consumption per "
    "kilometre is computed from a trustworthy distance.",
)

TEMPERATURE_LOGGER = area.declare(
    "temperature_logger",
    text("serial", required=True, unique=True, help="logger serial number"),
    ref("cold_store", "cold_store", required=True, help="store the logger monitors"),
    date_field("calibrated_on", required=True),
    date_field("calibration_due_on", required=True),
    integer(
        "offset_mdeg",
        minimum=-5000,
        maximum=5000,
        default=0,
        help="signed correction added to readings",
    ),
    count("interval_minutes", required=True, minimum=1, help="logging interval"),
    flow="active>calibration_due|retired; calibration_due>active|retired",
    summary="One calibrated temperature logger in a cold store. Its "
    "signed offset corrects every reading it takes; calibration due "
    "must follow calibration, and a retired logger takes no readings.",
)

LOGGER_READING = area.declare(
    "logger_reading",
    ref("logger", "temperature_logger", required=True, help="logger that took the reading"),
    date_field("recorded_on", required=True),
    text("recorded_at", required=True, help="time of day as HH:MM"),
    mdeg("temperature_mdeg", required=True, minimum=-30000, maximum=40000),
    mdeg(
        "corrected_mdeg",
        required=True,
        minimum=-35000,
        maximum=45000,
        help="reading plus logger offset",
    ),
    flow="recorded>reviewed|void; reviewed>void",
    summary="One logger observation. The corrected temperature must "
    "equal the raw reading plus the logger's calibration offset "
    "exactly; readings from a retired logger are refused.",
)

EXCURSION_ASSESSMENT = area.declare(
    "excursion_assessment",
    ref("excursion", "temperature_excursion", required=True, help="excursion assessed"),
    date_field("assessed_on", required=True),
    mdeg(
        "mean_kinetic_mdeg",
        required=True,
        minimum=-30000,
        maximum=40000,
        help="mean kinetic temperature over the excursion",
    ),
    count("minutes_above_limit", required=True, minimum=0),
    grams("product_at_risk_grams", minimum=0, default=0),
    choice(
        "product_disposition",
        "release",
        "shorten_shelf_life",
        "quarantine",
        "destroy",
        required=True,
    ),
    text("rationale", help="why this disposition is safe for the product"),
    flow="draft>approved|rejected; approved>closed; rejected>draft",
    summary="The product-safety assessment behind an excursion "
    "disposition: mean kinetic temperature, time above limit, and "
    "mass at risk. Approval is a second actor; releasing product "
    "after a long warm excursion needs a stated rationale.",
)

VEHICLE_TEMPERATURE_CHECK = area.declare(
    "vehicle_temperature_check",
    ref("vehicle", "vehicle", required=True, help="vehicle checked"),
    date_field("checked_on", required=True),
    text("checked_at", required=True, help="time of day as HH:MM"),
    mdeg("setpoint_mdeg", required=True, minimum=-30000, maximum=15000),
    mdeg("actual_mdeg", required=True, minimum=-30000, maximum=40000),
    boolean("within_band", default=0, help="actual within two degrees of setpoint"),
    text("checker", required=True),
    flow="recorded>verified|void; verified>void",
    summary="One load-space temperature check against the reefer "
    "setpoint before loading. The within-band flag must match the "
    "two-degree band arithmetic; an out-of-band vehicle is loaded "
    "only after a later in-band check, never by editing this one.",
)

COLD_CHAIN_HANDOVER = area.declare(
    "cold_chain_handover",
    ref("shipment", "shipment", required=True, help="shipment handed over"),
    date_field("handed_over_on", required=True),
    text("from_party", required=True, help="party releasing custody"),
    text("to_party", required=True, help="party accepting custody"),
    mdeg(
        "temperature_mdeg",
        required=True,
        minimum=-30000,
        maximum=40000,
        help="product temperature at handover",
    ),
    text("seal_number", help="tamper seal applied at handover"),
    text("dispute_note", help="why custody or condition is disputed"),
    flow="recorded>confirmed|disputed; disputed>resolved",
    summary="Custody of a shipment passing between parties with the "
    "product temperature at the moment of handover. Parties must "
    "differ; a warm handover above 8.000 C cannot be confirmed, "
    "only disputed and resolved with a note.",
)
