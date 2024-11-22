"""Sales declarations: customers, orders, invoices, payments, expenses."""

from creamline.declarations import (
    choice,
    count,
    date_field,
    integer,
    ref,
    text,
)
from creamline.registry import REGISTRY
from creamline.units import WEEKDAYS

area = REGISTRY.area("sales", "customers, orders, invoicing, payments, expenses")

CUSTOMER = area.declare(
    "customer",
    text("name", required=True, help="display name of the customer"),
    choice("channel", "wholesale", "retail", "market", "subscription", default="wholesale"),
    text("email", help="email of this customer"),
    count("payment_terms_days", minimum=0, maximum=365, default=14),
    integer("credit_limit_cents", minimum=0, default=0),
    flow="active>suspended|archived; suspended>active|archived",
    summary="A wholesale, retail, market, or subscription customer "
    "with payment terms and an optional credit limit in cents "
    "(0 means no limit stated).",
)

SALES_ORDER = area.declare(
    "sales_order",
    ref("customer", "customer", required=True, help="customer for this sales order"),
    date_field("ordered_on", required=True, help="date this sales order was ordered"),
    date_field("due_on", help="date this sales order was due"),
    text("notes", help="notes of this sales order"),
    flow="draft>confirmed|cancelled; confirmed>fulfilled|cancelled",
    summary="A customer order. Fulfilment allocates finished lots "
    "first-expired-first-out, all-or-nothing, in one transaction.",
)

ORDER_LINE = area.declare(
    "order_line",
    ref("order", "sales_order", required=True),
    text("product_name", required=True, help="product name of this order line"),
    count("units", required=True, minimum=1, help="units covered by this order line"),
    integer("unit_price_cents", required=True, minimum=0, help="order line unit price cents"),
    flow="pending>allocated|cancelled; allocated>shipped|cancelled",
    summary="One product line on an order at an exact unit price in "
    "cents. Lines are added while the order is draft.",
)

INVOICE = area.declare(
    "invoice",
    ref("customer", "customer", required=True, help="customer for this invoice"),
    ref("order", "sales_order"),
    date_field("issued_on", required=True, help="date this invoice was issued"),
    date_field("due_on", required=True, help="date this invoice was due"),
    integer("amount_cents", required=True, minimum=1, help="amount cents of this invoice"),
    integer("paid_cents", minimum=0, default=0, help="paid cents of this invoice"),
    flow="issued>part_paid|paid|overdue|void; part_paid>paid|overdue|void; "
    "overdue>part_paid|paid|void",
    summary="An invoice against a customer, optionally from an "
    "order. Paid amount tracks payments; status follows the "
    "outstanding balance exactly.",
)

PAYMENT = area.declare(
    "payment",
    ref("invoice", "invoice", required=True, help="invoice for this payment"),
    date_field("paid_on", required=True),
    integer("amount_cents", required=True, minimum=1, help="amount cents of this payment"),
    choice("method", "bank", "card", "cash", default="bank"),
    flow="recorded>void",
    summary="A payment against an invoice. Recording a payment "
    "updates the invoice balance and status in the same transaction; "
    "overpayment is refused.",
)

EXPENSE = area.declare(
    "expense",
    choice(
        "category",
        "cultures",
        "packaging",
        "utilities",
        "maintenance",
        "labour",
        "transport",
        "other",
        required=True,
    ),
    date_field("incurred_on", required=True),
    integer("amount_cents", required=True, minimum=1, help="amount cents of this expense"),
    text("supplier_name", help="supplier name of this expense"),
    text("notes", help="notes of this expense"),
    flow="recorded>approved|void; approved>void",
    summary="An operating expense by category. Approval is a "
    "segregation state: a second actor approves.",
)

STANDING_ORDER = area.declare(
    "standing_order",
    ref("customer", "customer", required=True, help="customer for this standing order"),
    text("product_name", required=True, help="product name of this standing order"),
    count("units", required=True, minimum=1, help="units covered by this standing order"),
    integer("unit_price_cents", required=True, minimum=0, help="standing order unit price cents"),
    choice("weekday", *WEEKDAYS, required=True),
    date_field("starts_on", required=True, help="starts on of this standing order"),
    date_field("ends_on"),
    flow="active>paused|cancelled; paused>active|cancelled",
    summary="A recurring weekly order for one customer and "
    "product. Generating on its weekday inside the window "
    "creates one draft sales order with the standing line; "
    "paused or out-of-window standing orders generate nothing.",
)
