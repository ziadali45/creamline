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

PURCHASE_REQUISITION = area.declare(
    "purchase_requisition",
    text("requested_by", required=True, help="who needs the purchase"),
    date_field("submitted_on", required=True, help="date the requisition was submitted"),
    date_field("needed_on", required=True, help="date the goods are needed by"),
    text("description", required=True, help="what is being requested"),
    integer("estimated_cost_cents", required=True, minimum=0, help="expected spend"),
    choice("urgency", "low", "normal", "high", "critical", required=True),
    flow="submitted>approved|declined; approved>ordered",
    summary="One internal purchase request before it becomes an "
    "order. Approval is segregated, the needed date may not "
    "precede submission, and ageing reports name stale requests.",
)

SUPPLIER_CLAIM = area.declare(
    "supplier_claim",
    ref("vendor", "vendor", required=True, help="vendor the claim is against"),
    ref("purchase_order", "purchase_order", help="order the claim relates to"),
    date_field("claimed_on", required=True, help="date the claim was raised"),
    choice("kind", "short_delivery", "damaged", "late", "quality", "pricing", required=True),
    integer("claim_amount_cents", required=True, minimum=1, help="amount claimed back"),
    integer("recovered_cents", minimum=0, default=0, help="amount actually recovered"),
    flow="open>settled|rejected",
    summary="Money claimed back from a vendor. Recovery may never "
    "exceed the claim, and settlement reporting shows recovery "
    "rate by vendor and claim kind.",
)

STOCK_COUNT = area.declare(
    "stock_count",
    date_field("counted_on", required=True, help="date the count happened"),
    text("location", required=True, help="store or room counted"),
    text("item", required=True, help="item counted"),
    count("expected_units", required=True, minimum=0, help="units the system expected"),
    count("counted_units", required=True, minimum=0, help="units actually found"),
    integer("unit_cost_cents", minimum=0, default=0, help="cost per unit for valuation"),
    flow="recorded>approved|void",
    summary="One physical count against the book figure. Variance "
    "is counted minus expected, valued at unit cost; approval is "
    "segregated so shrinkage is signed off by a second person.",
)

CONTRACT_PRICE = area.declare(
    "contract_price",
    ref("vendor", "vendor", required=True, help="vendor offering the price"),
    text("item", required=True, help="item the price covers"),
    integer("unit_price_cents", required=True, minimum=0, help="agreed unit price"),
    date_field("starts_on", required=True, help="date the price takes effect"),
    date_field("ends_on", required=True, help="date the price expires"),
    count("minimum_units", minimum=0, default=0, help="minimum order quantity"),
    flow="active>expired|superseded",
    summary="One agreed vendor price for a window. A vendor holds "
    "one active price per item at a time; expiring prices are "
    "reported before they lapse into spot pricing.",
)
