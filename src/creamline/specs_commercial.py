"""Commercial declarations: price lists and quotations."""

from creamline.declarations import bp, choice, count, date_field, integer, ref, text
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

DISCOUNT_AGREEMENT = area.declare(
    "discount_agreement",
    ref("customer", "customer", required=True, help="customer receiving the discount"),
    text("product_name", help="product discounted; blank means the whole range"),
    bp("discount_bp", required=True, minimum=1, maximum=5000, help="discount in basis points"),
    count("minimum_units", minimum=1, default=1, help="units needed before discount applies"),
    date_field("starts_on", required=True, help="date the agreement starts"),
    date_field("ends_on", required=True, help="date the agreement ends"),
    flow="draft>active|ended; active>ended",
    summary="One customer's negotiated discount for a window. "
    "A customer and product hold one active agreement at a time; "
    "blank product covers the whole range and overlaps any "
    "product-specific agreement for that customer.",
)

PRICE_CHANGE_REQUEST = area.declare(
    "price_change_request",
    text("product_name", required=True, help="product whose price would change"),
    choice("channel", "wholesale", "retail", "market", "subscription", required=True),
    integer("current_price_cents", required=True, minimum=0, help="price in force today"),
    integer("proposed_price_cents", required=True, minimum=0, help="price being requested"),
    date_field("effective_from", required=True, help="date the new price would start"),
    text("reason", required=True, help="why the price should move"),
    flow="submitted>approved|declined; approved>applied",
    summary="One proposed price move. Approval is segregated "
    "from the submitter; applying an approved request creates "
    "and activates the matching price entry, retiring the old "
    "current price in the same transaction.",
)

SALES_TARGET = area.declare(
    "sales_target",
    choice("channel", "wholesale", "retail", "market", "subscription", required=True),
    text("period", required=True, help="target month as YYYY-MM"),
    integer("target_cents", required=True, minimum=1, help="invoiced cents aimed for"),
    count("target_units", minimum=0, default=0, help="units aimed for, if stated"),
    flow="draft>confirmed|archived; confirmed>archived",
    summary="One channel's sales target for a month. One "
    "confirmed target per channel and period; attainment is "
    "measured against invoices issued to that channel's "
    "customers inside the period.",
)

CUSTOMER_TERMS = area.declare(
    "customer_terms",
    ref("customer", "customer", required=True, help="customer these terms govern"),
    integer("credit_limit_cents", required=True, minimum=0, help="most the customer may owe"),
    count("payment_terms_days", required=True, minimum=0, maximum=365, help="days to pay"),
    bp(
        "early_payment_discount_bp",
        minimum=0,
        maximum=1000,
        default=0,
        help="discount for paying inside the early window",
    ),
    count("early_window_days", minimum=0, maximum=90, default=0, help="days counting as early"),
    date_field("effective_from", required=True, help="date these terms take effect"),
    flow="active>suspended|closed; suspended>active|closed",
    summary="One customer's current credit terms. One active "
    "terms record per customer; exposure reporting sums open "
    "invoices against the limit so over-limit accounts are "
    "named before the next order ships.",
)
