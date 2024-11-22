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
