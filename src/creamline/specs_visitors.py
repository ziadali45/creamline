"""Visitor declarations: tours, tastings, export consignments."""

from creamline.declarations import choice, count, date_field, integer, ref, text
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
