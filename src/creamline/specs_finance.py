"""Finance declarations: credit notes, VAT returns, bank lines."""

from creamline.declarations import choice, date_field, integer, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("finance", "credit notes, VAT returns, bank reconciliation")

CREDIT_NOTE = area.declare(
    "credit_note",
    ref("invoice", "invoice", required=True),
    date_field("issued_on", required=True),
    integer("amount_cents", required=True, minimum=1),
    choice(
        "reason",
        ("damaged", "short_delivery", "quality", "pricing", "other"),
        required=True,
    ),
    flow="draft>issued|void; issued>void",
    summary="A credit against one invoice. Issuing reduces the "
    "invoice amount by the credit, never below what is already "
    "paid; voiding an issued note restores it exactly.",
)

VAT_RETURN = area.declare(
    "vat_return",
    text("period", required=True),
    integer("output_tax_cents", minimum=0, default=0),
    integer("input_tax_cents", minimum=0, default=0),
    date_field("filed_on"),
    flow="draft>filed|void",
    summary="One VAT period return. Net payable is output minus "
    "input tax; a negative net is a reclaim. One live return per "
    "period: a second draft for the same period is refused.",
)

BANK_TRANSACTION = area.declare(
    "bank_transaction",
    date_field("booked_on", required=True),
    integer("amount_cents", required=True),
    text("description", required=True),
    ref("payment", "payment"),
    flow="unmatched>matched|ignored; matched>unmatched",
    summary="One bank statement line, signed cents. Matching "
    "requires a payment of exactly the same amount that no other "
    "bank line has claimed.",
)
