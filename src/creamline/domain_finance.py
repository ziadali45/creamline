"""Finance domain rules: credit notes, VAT periods, bank matching.

Issuing a credit note reduces its invoice amount in the same
transaction, bounded by the outstanding balance so paid money is
never credited twice; voiding restores it. One live VAT return
per period. A bank line matches only an unclaimed payment of
exactly the same amount.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary

if TYPE_CHECKING:
    from creamline.store import Store

OPEN_INVOICE_STATES = ("issued", "part_paid", "overdue")


def _invoice_status(invoice: Record, amount: int) -> str:
    paid = int(invoice["paid_cents"] or 0)
    if paid >= amount:
        return "paid"
    if invoice["status"] == "overdue":
        return "overdue"
    return "part_paid" if paid > 0 else "issued"


def _credit_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    """Move the invoice in the same transaction as the note.

    Issuing reduces the invoice amount, bounded by outstanding so
    paid money is never credited twice. Voiding an issued note
    restores it; voiding a draft never touched the invoice.
    """
    invoice = store.get("invoice", str(record["invoice"]))
    credit = int(record["amount_cents"] or 0)
    if target == "issued":
        if invoice["status"] not in OPEN_INVOICE_STATES:
            raise conflict(
                "invoice_not_open",
                f"invoice {record['invoice']!r} is {invoice['status']}; "
                "credit notes issue against open invoices",
            )
        outstanding = int(invoice["amount_cents"] or 0) - int(invoice["paid_cents"] or 0)
        if credit > outstanding:
            raise conflict(
                "credit_exceeds_outstanding",
                f"credit {credit} cents exceeds outstanding {outstanding} "
                f"cents on invoice {record['invoice']!r}",
            )
        amount = int(invoice["amount_cents"] or 0) - credit
        action = "invoice_credited"
    elif target == "void" and record["status"] == "issued":
        amount = int(invoice["amount_cents"] or 0) + credit
        action = "invoice_credit_voided"
    else:
        return
    store.adjust(
        "invoice",
        str(record["invoice"]),
        {"amount_cents": amount, "status": _invoice_status(invoice, amount)},
        actor,
        action=action,
        detail=f"{credit} cents via {record['code']}",
    )


def _vat_validate(store: Store, values: Record, existing: Record | None) -> None:
    rows = store.conn.execute(
        "SELECT code FROM vat_returns WHERE period = ? AND status != 'void'",
        (values.get("period"),),
    ).fetchall()
    for (code,) in rows:
        if existing is None or code != existing["code"]:
            raise conflict(
                "vat_period_taken",
                f"period {values.get('period')!r} already has return {code!r}",
            )


def _bank_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "matched":
        return
    if not record.get("payment"):
        raise conflict(
            "bank_match_needs_payment",
            f"bank line {record['code']!r} names no payment to match",
        )
    payment = store.get("payment", str(record["payment"]))
    if int(payment["amount_cents"] or 0) != int(record["amount_cents"] or 0):
        raise conflict(
            "bank_amount_mismatch",
            f"bank line {record['amount_cents']} cents does not equal "
            f"payment {record['payment']!r} {payment['amount_cents']} cents",
        )
    claimed = store.conn.execute(
        "SELECT code FROM bank_transactions WHERE payment = ? AND status = 'matched'",
        (record["payment"],),
    ).fetchall()
    for (code,) in claimed:
        if code != record["code"]:
            raise conflict(
                "payment_already_matched",
                f"payment {record['payment']!r} already matched by {code!r}",
            )


def vat_net_cents(record: Record) -> int:
    """Net VAT: positive payable, negative reclaim."""
    return int(record["output_tax_cents"] or 0) - int(record["input_tax_cents"] or 0)


def unmatched_bank(store: Store) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = [
        {
            "code": row["code"],
            "booked_on": row["booked_on"],
            "amount_cents": row["amount_cents"],
            "description": row["description"],
        }
        for row in store.all_records("bank_transaction", filters={"status": "unmatched"})
    ]
    return sorted(rows, key=lambda row: str(row["booked_on"]))


def finance_summary(store: Store, today: date) -> dict[str, object]:
    credits = store.all_records("credit_note", filters={"status": "issued"})
    filed = store.all_records("vat_return", filters={"status": "filed"})
    unmatched = unmatched_bank(store)
    return merged_summary(
        store,
        {
            "credits_issued_cents": sum(int(row["amount_cents"] or 0) for row in credits),
            "vat_net_filed_cents": sum(vat_net_cents(row) for row in filed),
            "unmatched_bank_count": len(unmatched),
            "unmatched_bank_cents": sum(int(str(row["amount_cents"])) for row in unmatched),
        },
        credit_notes="credit_note",
        vat_returns="vat_return",
        bank_lines="bank_transaction",
    )


register("credit_note", Hooks(before_transition=_credit_before_transition))
register("vat_return", Hooks(validate=_vat_validate))
register("bank_transaction", Hooks(before_transition=_bank_before_transition))
