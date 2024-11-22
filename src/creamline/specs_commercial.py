"""Commercial declarations: price lists and quotations."""

from creamline.declarations import choice, count, date_field, integer, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("commercial", "channel price lists and customer quotations")

PRICE_ENTRY = area.declare(
    "price_entry",
    text("product_name", required=True, help="product name of this price entry"),
    choice("channel", "wholesale", "retail", "market", "subscription", required=True),
    integer("price_cents", required=True, minimum=0, help="price cents of this price entry"),
    date_field("effective_from", required=True),
    flow="draft>active|retired; active>retired",
    summary="One product price on one channel from one date. "
    "Activating an entry retires the previous active entry for "
    "the same product and channel in the same transaction, so "
    "exactly one current price exists.",
)

QUOTATION = area.declare(
    "quotation",
    ref("customer", "customer", required=True, help="customer for this quotation"),
    date_field("quoted_on", required=True),
    date_field("valid_until", required=True),
    flow="draft>sent|withdrawn; sent>accepted|declined|expired|withdrawn",
    summary="A priced offer to one customer. Lines are added "
    "while draft; sending requires at least one line and a "
    "validity window that has not already closed. An accepted "
    "quotation converts to a draft sales order exactly once.",
)

QUOTATION_LINE = area.declare(
    "quotation_line",
    ref("quotation", "quotation", required=True),
    text("product_name", required=True, help="product name of this quotation line"),
    count("units", required=True, minimum=1, help="units covered by this quotation line"),
    integer("unit_price_cents", required=True, minimum=0, help="quotation line unit price cents"),
    flow="quoted>withdrawn",
    summary="One quoted product line at an exact unit price. "
    "Quotation totals are exact sums over live lines.",
)
