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

JOURNAL_ENTRY = area.declare(
    "journal_entry",
    date_field("posted_on", required=True, help="accounting date of this journal entry"),
    text("memo", required=True, help="why this journal entry exists"),
    choice("source", "manual", "accrual", "depreciation", "correction", "opening", required=True),
    flow="draft>approved|void; approved>posted|void",
    summary="One double-entry journal. Approval is segregated from "
    "the creator; posting requires at least two lines whose debits "
    "equal their credits exactly, and posted entries never change.",
)

JOURNAL_LINE = area.declare(
    "journal_line",
    ref("entry", "journal_entry", required=True, help="journal entry this line belongs to"),
    text("account", required=True, help="ledger account debited or credited"),
    integer("debit_cents", minimum=0, default=0, help="debit side of this journal line"),
    integer("credit_cents", minimum=0, default=0, help="credit side of this journal line"),
    flow="recorded>void",
    summary="One side of a journal entry: exactly one of debit or "
    "credit is positive. Lines may only be added while the entry "
    "is still a draft, so an approved journal cannot drift.",
)

BANK_RECONCILIATION = area.declare(
    "bank_reconciliation",
    text("account_name", required=True, help="bank account being reconciled"),
    text("period", required=True, help="statement period as YYYY-MM"),
    integer("statement_balance_cents", required=True, help="closing balance on the bank statement"),
    integer("book_balance_cents", required=True, help="closing balance in the ledger"),
    date_field("reconciled_on", help="date this reconciliation was completed"),
    flow="draft>completed|void",
    summary="One statement period reconciled to the ledger. "
    "Completion requires book balance plus reconciling items to "
    "equal the statement balance to the cent.",
)

RECONCILING_ITEM = area.declare(
    "reconciling_item",
    ref(
        "reconciliation",
        "bank_reconciliation",
        required=True,
        help="reconciliation this item explains",
    ),
    choice(
        "kind",
        "outstanding_cheque",
        "deposit_in_transit",
        "bank_fee",
        "interest",
        "error",
        required=True,
    ),
    integer("amount_cents", required=True, help="signed amount explaining the difference"),
    date_field("expected_clear_on", help="when this item should clear the bank"),
    flow="recorded>cleared|void",
    summary="One explained difference between ledger and statement. "
    "Items are added while the reconciliation is a draft and "
    "marked cleared when they appear on a later statement.",
)

PERIOD_CLOSE = area.declare(
    "period_close",
    text("period", required=True, unique=True, help="accounting period as YYYY-MM"),
    date_field("closed_on", help="date this period was closed"),
    text("notes", help="close notes for the next reader"),
    flow="open>closed; closed>open",
    summary="The month-end close record for one period. Closing is "
    "refused while draft journals or incomplete reconciliations "
    "for the period remain; reopening is a deliberate transition.",
)


DUNNING_NOTICE = area.declare(
    "dunning_notice",
    ref("invoice", "invoice", required=True, help="invoice being chased"),
    date_field("sent_on", required=True, help="date the notice was sent"),
    count("level", required=True, minimum=1, maximum=4, help="escalation level, 1 to 4"),
    choice("channel", "email", "post", "phone", required=True),
    integer("fee_cents", minimum=0, default=0, help="late fee charged with this notice"),
    flow="sent>acknowledged|void",
    summary="One escalation step chasing an open invoice. Levels "
    "climb one at a time from the live notices already sent, a "
    "fee rides only on level two or later, and a paid or void "
    "invoice is never chased.",
)

PAYMENT_PROMISE = area.declare(
    "payment_promise",
    ref("invoice", "invoice", required=True, help="invoice the promise covers"),
    date_field("promised_on", required=True, help="date payment was promised for"),
    integer("amount_cents", required=True, minimum=1, help="amount promised"),
    text("contact", help="who made the promise"),
    flow="promised>kept|broken|cancelled",
    summary="A customer's dated promise to pay part or all of an "
    "open invoice. One live promise per invoice, never more than "
    "the outstanding balance, and broken promises stay on the "
    "record when credit is reviewed.",
)

BAD_DEBT_WRITE_OFF = area.declare(
    "bad_debt_write_off",
    ref("invoice", "invoice", required=True, help="invoice proposed for write-off"),
    date_field("proposed_on", required=True, help="date the write-off was proposed"),
    integer("amount_cents", required=True, minimum=1, help="amount to write off"),
    choice("reason", "insolvent", "untraceable", "disputed", "uneconomic", required=True),
    flow="proposed>approved|rejected; approved>recovered",
    summary="A proposed write-off of overdue debt. Approval is a "
    "second pair of eyes, the amount never exceeds what is "
    "outstanding, one live proposal per invoice, and a later "
    "recovery is recorded rather than rewriting history.",
)

CREDIT_HOLD = area.declare(
    "credit_hold",
    ref("customer", "customer", required=True, help="customer placed on hold"),
    date_field("placed_on", required=True, help="date the hold was placed"),
    choice("reason", "overdue", "broken_promises", "limit_breach", "dispute", required=True),
    integer("overdue_cents_at_placement", minimum=0, default=0, help="overdue balance then"),
    flow="active>released",
    summary="A stop on further credit for one customer. One active "
    "hold per customer, and release refuses while the customer "
    "still carries overdue invoices, so the hold cannot be "
    "lifted by forgetting why it was placed.",
)

AGEING_SNAPSHOT = area.declare(
    "ageing_snapshot",
    date_field("as_of", required=True, help="date the ageing was struck"),
    integer("current_cents", minimum=0, default=0, help="not yet due"),
    integer("days_1_30_cents", minimum=0, default=0, help="1 to 30 days overdue"),
    integer("days_31_60_cents", minimum=0, default=0, help="31 to 60 days overdue"),
    integer("days_61_90_cents", minimum=0, default=0, help="61 to 90 days overdue"),
    integer("over_90_cents", minimum=0, default=0, help="over 90 days overdue"),
    integer("total_cents", required=True, minimum=0, help="total receivables"),
    count("open_invoices", minimum=0, default=0, help="open invoices counted"),
    flow="recorded>void",
    summary="Receivables ageing struck at a date, in five buckets "
    "by days past due. Buckets sum to the total exactly and one "
    "live snapshot stands per date, so month-end ageing can be "
    "compared without recomputing history.",
)
