"""Visitor declarations: tours, tastings, export consignments."""

from creamline.declarations import (
    boolean,
    choice,
    count,
    date_field,
    grams,
    integer,
    mdeg,
    ref,
    text,
)
from creamline.registry import REGISTRY

area = REGISTRY.area("visitors", "creamery tours and tastings, export consignments and documents")

TOUR_BOOKING = area.declare(
    "tour_booking",
    text("visitor_name", required=True, help="visitor name of this tour booking"),
    text("contact_email", help="contact email of this tour booking"),
    date_field("tour_on", required=True),
    text("starts_at", required=True, help="starts at of this tour booking"),
    count("party_size", required=True, minimum=1, maximum=40),
    integer("price_cents_per_person", minimum=0, default=0),
    flow="booked>checked_in|cancelled|no_show; checked_in>completed",
    summary="One guided-tour booking. Overlapping tours on the same "
    "day are refused: one guide walks one party at a time, each "
    "tour occupying ninety minutes from its start.",
)

TASTING_SESSION = area.declare(
    "tasting_session",
    date_field("session_on", required=True),
    text("host", required=True),
    text("theme", required=True),
    count("seats", required=True, minimum=1, maximum=60),
    count("booked_seats", minimum=0, default=0),
    integer("price_cents_per_seat", minimum=0, default=0),
    flow="scheduled>held|cancelled",
    summary="One hosted tasting with fixed seats. Bookings increment "
    "booked_seats through tasting bookings and may not oversell.",
)

TASTING_BOOKING = area.declare(
    "tasting_booking",
    ref("session", "tasting_session", required=True),
    text("visitor_name", required=True, help="visitor name of this tasting booking"),
    count("seats", required=True, minimum=1),
    flow="booked>attended|cancelled|no_show",
    summary="Seats reserved at one tasting session. Creating the "
    "booking reserves the seats atomically; cancelling releases them.",
)

EXPORT_CONSIGNMENT = area.declare(
    "export_consignment",
    ref("customer", "customer", required=True, help="customer for this export consignment"),
    text("destination_country", required=True),
    date_field("shipped_on"),
    text("carrier"),
    text("customs_reference"),
    flow="prepared>shipped|delivered|cancelled; shipped>delivered",
    summary="One export shipment. Shipping requires a customs "
    "reference and every required export document verified.",
)

EXPORT_DOCUMENT = area.declare(
    "export_document",
    ref("consignment", "export_consignment", required=True, help="export document consignment"),
    choice(
        "kind",
        "health_certificate",
        "certificate_of_origin",
        "invoice",
        "packing_list",
        required=True,
    ),
    text("reference", required=True),
    date_field("issued_on"),
    flow="prepared>verified|rejected; rejected>prepared",
    summary="One export document for a consignment. Health "
    "certificate, origin, invoice, and packing list must all be "
    "verified before the consignment ships.",
)

CONSIGNMENT_LINE = area.declare(
    "consignment_line",
    ref("consignment", "export_consignment", required=True, help="consignment line consignment"),
    ref("finished_lot", "finished_lot", required=True, help="consignment line finished lot"),
    count("units", required=True, minimum=1, help="units covered by this consignment line"),
    flow="packed>removed",
    summary="Units of one finished lot packed into an export "
    "consignment. Lines change only while the consignment is "
    "prepared, and packed units across live lines may not "
    "exceed the lot's recorded quantity.",
)

PRIVATE_EVENT = area.declare(
    "private_event",
    text("host_name", required=True, help="who is hiring the space"),
    date_field("event_on", required=True, help="date of the private event"),
    text("starts_at", required=True, help="event start time as HH:MM"),
    text("ends_at", required=True, help="event end time as HH:MM"),
    choice("venue", "tasting_room", "cave", "courtyard", required=True),
    count("guests", required=True, minimum=1, help="expected guest count"),
    integer("hire_fee_cents", required=True, minimum=0, help="venue hire fee"),
    integer("deposit_cents", minimum=0, default=0, help="deposit already taken"),
    flow="enquiry>confirmed|cancelled; confirmed>completed|cancelled",
    summary="One private hire of the tasting room, cave, or "
    "courtyard. Venue capacities are hard limits, confirmed "
    "events may not overlap in the same venue, and the deposit "
    "may never exceed the hire fee.",
)

VISITOR_FEEDBACK = area.declare(
    "visitor_feedback",
    date_field("visit_on", required=True, help="date of the visit being rated"),
    choice("source", "tour", "tasting", "event", "shop", required=True),
    count("rating", required=True, minimum=1, maximum=5, help="overall rating out of five"),
    boolean("would_return", default=0, help="whether they would visit again"),
    text("comment", help="what the visitor said, in their words"),
    flow="recorded>void",
    summary="One visitor's verdict. Reporting averages ratings by "
    "source, counts would-return share, and names low ratings "
    "with comments so a bad day is followed up, not averaged away.",
)

FREIGHT_BOOKING = area.declare(
    "freight_booking",
    ref("consignment", "export_consignment", required=True, help="shipment being freighted"),
    text("carrier", required=True, help="freight carrier handling the shipment"),
    choice("mode", "road", "sea", "air", "rail", required=True),
    date_field("booked_on", required=True, help="date the freight was booked"),
    date_field("departs_on", required=True, help="scheduled departure date"),
    date_field("arrives_on", help="scheduled or actual arrival date"),
    integer("freight_cost_cents", required=True, minimum=0, help="freight charge"),
    integer("insurance_cents", minimum=0, default=0, help="cargo insurance premium"),
    flow="booked>in_transit|cancelled; in_transit>delivered",
    summary="One freight leg for an export consignment. Dates run "
    "booked, departs, arrives in order, and cost per kilogram "
    "divides by the manifest weight, never a stated weight.",
)

CUSTOMS_DECLARATION = area.declare(
    "customs_declaration",
    ref("consignment", "export_consignment", required=True, help="shipment declared"),
    text("declaration_number", required=True, unique=True, help="customs entry number"),
    date_field("declared_on", required=True, help="date the declaration was lodged"),
    integer("customs_value_cents", required=True, minimum=0, help="declared customs value"),
    count("duty_bp", minimum=0, maximum=10000, default=0, help="duty rate in basis points"),
    integer("duty_paid_cents", minimum=0, default=0, help="duty actually paid"),
    flow="lodged>cleared|held; held>cleared",
    summary="One customs entry for a consignment. Expected duty is "
    "declared value times the duty rate; variance against duty "
    "paid is reported, and held declarations stay visible until "
    "they clear.",
)


EXPORT_PACK = area.declare(
    "export_pack",
    ref("consignment", "export_consignment", required=True, help="consignment this pack ships in"),
    text("pack_number", required=True, help="printed number on the outer pack"),
    date_field("packed_on", required=True, help="date the pack was closed"),
    grams("gross_grams", required=True, minimum=1, help="scale weight of the closed pack"),
    grams("tare_grams", required=True, minimum=0, help="packaging weight inside the gross"),
    grams("net_grams", required=True, minimum=1, help="cheese weight inside the pack"),
    text("seal_number", help="tamper seal applied when the pack is sealed"),
    ref("pallet", "export_pallet", help="export pallet the pack is stacked on"),
    flow="packed>sealed|opened; sealed>shipped|opened; opened>sealed",
    summary="One outer pack inside an export consignment. Gross is "
    "tare plus net exactly, a pack number is live once per "
    "consignment, sealing needs the seal number recorded, and a "
    "pack ships only after a passing inspection.",
)

PACK_LINE = area.declare(
    "pack_line",
    ref("pack", "export_pack", required=True, help="pack this line was packed into"),
    ref("finished_lot", "finished_lot", required=True, help="lot the units came from"),
    count("units", required=True, minimum=1, help="units of the lot in the pack"),
    grams("unit_weight_grams", required=True, minimum=1, help="weight of one unit"),
    flow="packed>removed",
    summary="Units of one finished lot inside one export pack. Lines "
    "change only while the pack is open, and line weight across "
    "live lines may not exceed the pack net weight.",
)

EXPORT_PALLET = area.declare(
    "export_pallet",
    ref("consignment", "export_consignment", required=True, help="consignment on this pallet"),
    count("position", required=True, minimum=1, help="loading position in the vehicle"),
    date_field("stacked_on", required=True, help="date packs were stacked"),
    grams("max_load_grams", required=True, minimum=1, help="rated load for this pallet"),
    flow="built>wrapped|broken_down; wrapped>loaded",
    summary="One export pallet at a loading position. A position is "
    "live once per consignment, wrapping needs at least one pack "
    "stacked, and stacked gross weight may not exceed the rated "
    "load.",
)

PACK_INSPECTION = area.declare(
    "pack_inspection",
    ref("pack", "export_pack", required=True, help="pack inspected"),
    date_field("inspected_on", required=True, help="date of the inspection"),
    text("inspector", required=True, help="who inspected the pack"),
    choice("result", "pass", "fail", required=True, help="inspection verdict"),
    count("defect_count", minimum=0, default=0, help="defects found"),
    text("notes", help="what the inspector saw"),
    flow="recorded>void",
    summary="One inspection of an export pack. A pass finds no "
    "defects and a fail names at least one; the latest inspection "
    "decides whether a sealed pack may ship.",
)

TEMPERATURE_INDICATOR = area.declare(
    "temperature_indicator",
    ref("pack", "export_pack", required=True, help="pack carrying the indicator"),
    choice("indicator_type", "chemical", "electronic", required=True),
    mdeg("threshold_mdeg", required=True, help="temperature the indicator trips at"),
    boolean("triggered", default=0, help="indicator showed a breach"),
    date_field("read_on", help="date the indicator was read"),
    flow="armed>read|void",
    summary="One temperature indicator riding inside an export pack. "
    "Reading it records the date, a triggered indicator is never "
    "quietly re-armed, and readiness reporting names every "
    "triggered pack before the consignment ships.",
)
