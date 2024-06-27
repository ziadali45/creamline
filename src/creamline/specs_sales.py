"""Sales declarations: customers, orders, invoices, payments, expenses."""

from creamline.declarations import (
    choice,
    count,
    date_field,
    integer,
    ref,
    text,
)
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("sales", "customers, orders, invoicing, payments, expenses")

area.add(
    entity(
        "customer",
        (
            text("name", required=True),
            choice(
                "channel", ("wholesale", "retail", "market", "subscription"), default="wholesale"
            ),
            text("email"),
            count("payment_terms_days", minimum=0, maximum=365, default=14),
            integer("credit_limit_cents", minimum=0, default=0),
        ),
        flow="active>suspended|archived; suspended>active|archived",
        summary="A wholesale, retail, market, or subscription customer "
        "with payment terms and an optional credit limit in cents "
        "(0 means no limit stated).",
    )
)

area.add(
    entity(
        "sales_order",
        (
            ref("customer", "customer", required=True),
            date_field("ordered_on", required=True),
            date_field("due_on"),
            text("notes"),
        ),
        flow="draft>confirmed|cancelled; confirmed>fulfilled|cancelled",
        summary="A customer order. Fulfilment allocates finished lots "
        "first-expired-first-out, all-or-nothing, in one transaction.",
    )
)

area.add(
    entity(
        "order_line",
        (
            ref("order", "sales_order", required=True),
            text("product_name", required=True),
            count("units", required=True, minimum=1),
            integer("unit_price_cents", required=True, minimum=0),
        ),
        flow="pending>allocated|cancelled; allocated>shipped|cancelled",
        summary="One product line on an order at an exact unit price in "
        "cents. Lines are added while the order is draft.",
    )
)

area.add(
    entity(
        "invoice",
        (
            ref("customer", "customer", required=True),
            ref("order", "sales_order"),
            date_field("issued_on", required=True),
            date_field("due_on", required=True),
            integer("amount_cents", required=True, minimum=1),
            integer("paid_cents", minimum=0, default=0),
        ),
        flow="issued>part_paid|paid|overdue|void; part_paid>paid|overdue|void; "
        "overdue>part_paid|paid|void",
        summary="An invoice against a customer, optionally from an "
        "order. Paid amount tracks payments; status follows the "
        "outstanding balance exactly.",
    )
)

area.add(
    entity(
        "payment",
        (
            ref("invoice", "invoice", required=True),
            date_field("paid_on", required=True),
            integer("amount_cents", required=True, minimum=1),
            choice("method", ("bank", "card", "cash"), default="bank"),
        ),
        flow="recorded>void",
        summary="A payment against an invoice. Recording a payment "
        "updates the invoice balance and status in the same transaction; "
        "overpayment is refused.",
    )
)

area.add(
    entity(
        "expense",
        (
            choice(
                "category",
                (
                    "cultures",
                    "packaging",
                    "utilities",
                    "maintenance",
                    "labour",
                    "transport",
                    "other",
                ),
                required=True,
            ),
            date_field("incurred_on", required=True),
            integer("amount_cents", required=True, minimum=1),
            text("supplier_name"),
            text("notes"),
        ),
        flow="recorded>approved|void; approved>void",
        summary="An operating expense by category. Approval is a "
        "segregation state: a second actor approves.",
    )
)
