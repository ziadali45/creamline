"""Packaging declarations: runs, labels, finished lots, pallets."""

from creamline.declarations import (
    choice,
    count,
    date_field,
    grams,
    integer,
    ref,
    text,
)
from creamline.registry import REGISTRY

area = REGISTRY.area("packaging", "packaging, labelling, finished lots, pallets")

PACKAGING_RUN = area.declare(
    "packaging_run",
    text("product_name", required=True, help="product name of this packaging run"),
    ref("wheel", "cheese_wheel"),
    ref("cut", "wheel_cut"),
    date_field("packed_on", required=True, help="date this packaging run was packed"),
    count("units", required=True, minimum=1, help="units covered by this packaging run"),
    grams("unit_weight_grams", required=True, minimum=1, help="packaging run unit weight grams"),
    count("shelf_life_days", required=True, minimum=1),
    flow="planned>packing|abandoned; packing>completed|abandoned",
    summary="One packing run turning cut cheese into saleable units "
    "with a shelf life. Finished lots inherit expiry from the run.",
)

LABEL_BATCH = area.declare(
    "label_batch",
    ref("run", "packaging_run", required=True, help="packaging run for this label batch"),
    count("label_count", required=True, minimum=1),
    date_field("printed_on", required=True),
    text("template"),
    flow="printed>applied|void; applied>void",
    summary="Labels printed for a run. Print count may exceed units "
    "by at most five percent for spoilage; more is a miscount.",
)

FINISHED_LOT = area.declare(
    "finished_lot",
    ref("run", "packaging_run", required=True, help="packaging run for this finished lot"),
    text("product_name", required=True, help="product name of this finished lot"),
    count("units", required=True, minimum=0),
    grams("unit_weight_grams", required=True, minimum=1, help="finished lot unit weight grams"),
    date_field("packed_on", required=True, help="date this finished lot was packed"),
    date_field("expires_on", required=True, help="expires on of this finished lot"),
    integer("unit_price_cents", required=True, minimum=0, help="finished lot unit price cents"),
    choice("channel", "wholesale", "retail", "market", "subscription", default="wholesale"),
    flow="available>reserved|shipped|expired|recalled; "
    "reserved>available|shipped|recalled; shipped>recalled; "
    "expired>recalled",
    summary="A saleable lot with expiry and exact unit price in "
    "cents. Sales allocate first-expired-first-out across lots.",
)

PALLET = area.declare(
    "pallet",
    ref("lot", "finished_lot", required=True, help="finished lot for this pallet"),
    text("location", required=True),
    count("units", required=True, minimum=1, help="units covered by this pallet"),
    flow="stored>shipped|archived; shipped>archived",
    summary="Units of one lot stored on a pallet at a location. "
    "Pallet units across a lot cannot exceed the lot.",
)

PALLET_MOVEMENT = area.declare(
    "pallet_movement",
    ref("pallet", "pallet", required=True),
    text("from_location", required=True),
    text("to_location", required=True),
    date_field("moved_on", required=True, help="date this pallet movement was moved"),
    text("reason", help="reason of this pallet movement"),
    flow="recorded>void",
    summary="One pallet moved between storage locations. "
    "Recording the movement moves the pallet; the stated "
    "origin must match where the pallet actually sits, and "
    "voiding moves it back while it still sits at the "
    "destination.",
)

LABEL_REPRINT = area.declare(
    "label_reprint",
    ref("label_batch", "label_batch", required=True),
    count("units", required=True, minimum=1, help="units covered by this label reprint"),
    choice("reason", "damaged", "misprinted", "lost", "template_change", required=True),
    date_field("reprinted_on", required=True),
    text("note", help="note of this label reprint"),
    flow="recorded>void",
    summary="Labels reprinted against one original batch because "
    "the first printing was damaged, misprinted, or lost. "
    "Cumulative reprints cannot exceed the original print "
    "count: beyond that the batch itself is wrong and must be "
    "voided and reprinted whole, not patched.",
)
