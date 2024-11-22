"""Finance declarations: credit notes, VAT returns, bank lines."""

from creamline.declarations import choice, count, date_field, integer, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("finance", "credit notes, VAT returns, bank reconciliation")

CREDIT_NOTE = area.declare(
    "credit_note",
    ref("invoice", "invoice", required=True, help="invoice for this credit note"),
    date_field("issued_on", required=True, help="date this credit note was issued"),
    integer("amount_cents", required=True, minimum=1, help="amount cents of this credit note"),
    choice("reason", "damaged", "short_delivery", "quality", "pricing", "other", required=True),
    flow="draft>issued|void; issued>void",
    summary="A credit against one invoice. Issuing reduces the "
    "invoice amount by the credit, never below what is already "
    "paid; voiding an issued note restores it exactly.",
)

VAT_RETURN = area.declare(
    "vat_return",
    text("period", required=True, help="period of this vat return"),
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
    text("description", required=True, help="description of this bank transaction"),
    ref("payment", "payment"),
    flow="unmatched>matched|ignored; matched>unmatched",
    summary="One bank statement line, signed cents. Matching "
    "requires a payment of exactly the same amount that no other "
    "bank line has claimed.",
)

PAYMENT_PLAN = area.declare(
    "payment_plan",
    ref("invoice", "invoice", required=True, help="invoice for this payment plan"),
    integer("total_cents", required=True, minimum=1),
    count("instalments", required=True, minimum=2, maximum=24),
    date_field("first_due_on", required=True),
    count("interval_days", minimum=1, default=30),
    flow="active>completed|defaulted|cancelled",
    summary="An instalment plan over one open invoice's "
    "outstanding balance, snapshotted at creation. One active "
    "plan per invoice; the split is exact, remainder cents "
    "landing on the earliest instalments.",
)

PLAN_INSTALMENT = area.declare(
    "plan_instalment",
    ref("plan", "payment_plan", required=True),
    count("sequence", required=True, minimum=1, help="sequence of this plan instalment"),
    date_field("due_on", required=True, help="date this plan instalment was due"),
    integer("amount_cents", required=True, minimum=1, help="amount cents of this plan instalment"),
    integer("paid_cents", minimum=0, default=0, help="paid cents of this plan instalment"),
    flow="due>paid|missed|waived; missed>paid|waived",
    summary="One scheduled instalment. Paying records a real "
    "payment against the invoice and marks the instalment paid "
    "exactly when its amount is covered.",
)
