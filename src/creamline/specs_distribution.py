"""Distribution declarations: cold stores, vehicles, runs, shipments."""

from creamline.declarations import choice, count, date_field, grams, mdeg, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area(
    "distribution", "cold stores, temperature logs, vehicles, delivery runs, shipments"
)

COLD_STORE = area.declare(
    "cold_store",
    text("name", required=True),
    text("location"),
    count("capacity_pallets", minimum=0, default=0),
    mdeg("target_mdeg", minimum=-30000, maximum=15000, default=4000),
    flow="active>maintenance|archived; maintenance>active|archived",
    summary="A finished-goods cold store with a target temperature. "
    "Temperature logs attach here; excursions above 8.000 C need a "
    "corrective action on the log itself.",
)

TEMPERATURE_LOG = area.declare(
    "temperature_log",
    ref("cold_store", "cold_store", required=True),
    date_field("logged_on", required=True),
    mdeg("temperature_mdeg", required=True, minimum=-30000, maximum=40000),
    text("logger"),
    text("corrective_action"),
    flow="recorded>void",
    summary="One cold-store temperature reading. A reading above "
    "8.000 C is an excursion and is refused without a corrective "
    "action, so the record can never silently hide a warm store.",
)

VEHICLE = area.declare(
    "vehicle",
    text("registration", required=True, unique=True),
    choice("kind", ("refrigerated_van", "refrigerated_truck", "cargo_bike"), required=True),
    grams("capacity_grams", minimum=0, default=0),
    flow="active>maintenance|retired; maintenance>active|retired",
    summary="One delivery vehicle. Delivery runs attach here; a "
    "vehicle in maintenance or retired cannot take a new run.",
)

DELIVERY_RUN = area.declare(
    "delivery_run",
    ref("vehicle", "vehicle", required=True),
    date_field("run_on", required=True),
    text("driver", required=True),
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
    ref("delivery_run", "delivery_run", required=True),
    ref("customer", "customer", required=True),
    ref("finished_lot", "finished_lot", required=True),
    count("units", required=True, minimum=1),
    date_field("delivered_on"),
    flow="loaded>delivered|returned",
    summary="Units of one finished lot carried on one run to one "
    "customer. Units may not exceed the lot's recorded quantity.",
)

ROUTE_STOP = area.declare(
    "route_stop",
    ref("delivery_run", "delivery_run", required=True),
    ref("customer", "customer", required=True),
    count("sequence", required=True, minimum=1),
    count("planned_units", required=True, minimum=1),
    count("delivered_units", minimum=0, default=0),
    text("arrived_at"),
    flow="pending>delivered|skipped",
    summary="One customer stop on a delivery run, in route order. "
    "Sequence is unique among live stops on the run; delivered "
    "units may not exceed planned units for the stop.",
)
