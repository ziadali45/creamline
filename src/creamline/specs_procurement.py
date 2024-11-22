"""Procurement declarations: vendors, purchase orders, goods receipts."""

from creamline.declarations import choice, count, date_field, integer, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("procurement", "vendors, purchase orders for cultures and packaging, receipts")

VENDOR = area.declare(
    "vendor",
    text("name", required=True, help="display name of the vendor"),
    choice(
        "supplies",
        "cultures",
        "rennet",
        "packaging",
        "ingredients",
        "equipment",
        "services",
        required=True,
    ),
    text("contact_email", help="contact email of this vendor"),
    count("payment_terms_days", minimum=0, maximum=365, default=30),
    summary="A supplier of cultures, rennet, packaging, ingredients, "
    "equipment, or services to the creamery.",
)

PURCHASE_ORDER = area.declare(
    "purchase_order",
    ref("vendor", "vendor", required=True),
    date_field("ordered_on", required=True, help="date this purchase order was ordered"),
    date_field("expected_on"),
    flow="draft>approved|cancelled; approved>received|cancelled",
    summary="One purchase order. Approval needs a second actor; "
    "receiving is complete only when every line is fully receipted.",
)

PURCHASE_LINE = area.declare(
    "purchase_line",
    ref("purchase_order", "purchase_order", required=True),
    text("description", required=True, help="description of this purchase line"),
    count("units", required=True, minimum=1, help="units covered by this purchase line"),
    integer("unit_price_cents", required=True, minimum=0, help="purchase line unit price cents"),
    count("received_units", minimum=0, default=0),
    flow="open>complete|cancelled",
    summary="One ordered line. Receipts increment received_units; "
    "the line completes exactly at the ordered quantity.",
)

GOODS_RECEIPT = area.declare(
    "goods_receipt",
    ref("purchase_line", "purchase_line", required=True),
    date_field("received_on", required=True, help="date this goods receipt was received"),
    count("units", required=True, minimum=1, help="units covered by this goods receipt"),
    text("lot_reference"),
    flow="recorded>void",
    summary="One delivery against a purchase line. Cumulative "
    "receipts may not exceed the ordered quantity.",
)
