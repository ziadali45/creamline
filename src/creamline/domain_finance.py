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
    code = store.conflicting_code(
        "vat_return",
        {"period": values.get("period")},
        exclude_statuses=("void",),
        existing_code=str(existing["code"]) if existing else None,
    )
    if code is not None:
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
    code = store.conflicting_code(
        "bank_transaction",
        {"payment": record["payment"], "status": "matched"},
        existing_code=str(record["code"]),
    )
    if code is not None:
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


def split_instalments(total_cents: int, count: int) -> list[int]:
    """Exact split: remainder cents land on the earliest instalments."""
    base, remainder = divmod(total_cents, count)
    return [base + 1 if index < remainder else base for index in range(count)]


def create_payment_plan(
    store: Store,
    plan_code: str,
    invoice_code: str,
    instalments: int,
    first_due: date,
    interval_days: int,
    actor: str,
) -> dict[str, object]:
    """Snapshot an open invoice's outstanding balance into a plan."""
    from datetime import timedelta

    with store.transaction():
        invoice = store.get("invoice", invoice_code)
        if invoice["status"] not in OPEN_INVOICE_STATES:
            raise conflict(
                "invoice_not_open",
                f"invoice {invoice_code!r} is {invoice['status']}; plans cover open invoices",
            )
        existing = store.conflicting_code(
            "payment_plan", {"invoice": invoice_code, "status": "active"}
        )
        if existing is not None:
            raise conflict(
                "plan_already_active",
                f"invoice {invoice_code!r} already has active plan {existing!r}",
            )
        outstanding = int(invoice["amount_cents"] or 0) - int(invoice["paid_cents"] or 0)
        if outstanding <= 0:
            raise conflict(
                "nothing_outstanding",
                f"invoice {invoice_code!r} has no outstanding balance",
            )
        if instalments > outstanding:
            raise conflict(
                "instalments_exceed_balance",
                f"{instalments} instalments cannot split {outstanding} cents "
                "into whole-cent instalments of at least one cent",
            )
        store.create(
            "payment_plan",
            plan_code,
            {
                "invoice": invoice_code,
                "total_cents": outstanding,
                "instalments": instalments,
                "first_due_on": first_due.isoformat(),
                "interval_days": interval_days,
            },
            actor,
        )
        amounts = split_instalments(outstanding, instalments)
        schedule: list[dict[str, object]] = []
        for index, amount in enumerate(amounts, start=1):
            due = first_due + timedelta(days=interval_days * (index - 1))
            code = f"{plan_code}-i{index}"
            store.create(
                "plan_instalment",
                code,
                {
                    "plan": plan_code,
                    "sequence": index,
                    "due_on": due.isoformat(),
                    "amount_cents": amount,
                },
                actor,
            )
            schedule.append(
                {"code": code, "sequence": index, "due_on": due.isoformat(), "amount_cents": amount}
            )
        return {
            "plan": plan_code,
            "invoice": invoice_code,
            "total_cents": outstanding,
            "schedule": schedule,
        }


def pay_instalment(
    store: Store,
    instalment_code: str,
    amount_cents: int,
    paid_on: date,
    actor: str,
) -> dict[str, object]:
    """Pay toward one instalment, recording a real invoice payment."""
    with store.transaction():
        instalment = store.get("plan_instalment", instalment_code)
        if instalment["status"] not in ("due", "missed"):
            raise conflict(
                "instalment_not_payable",
                f"instalment {instalment_code!r} is {instalment['status']}",
            )
        remaining = int(instalment["amount_cents"] or 0) - int(instalment["paid_cents"] or 0)
        if amount_cents <= 0 or amount_cents > remaining:
            raise conflict(
                "instalment_payment_invalid",
                f"payment {amount_cents} cents against remaining "
                f"{remaining} cents on instalment {instalment_code!r}",
            )
        plan = store.get("payment_plan", str(instalment["plan"]))
        payment_code = f"{instalment_code}-pay-{int(instalment['paid_cents'] or 0) + amount_cents}"
        store.create(
            "payment",
            payment_code,
            {
                "invoice": plan["invoice"],
                "paid_on": paid_on.isoformat(),
                "amount_cents": amount_cents,
                "method": "bank",
            },
            actor,
        )
        paid = int(instalment["paid_cents"] or 0) + amount_cents
        changes: dict[str, str | int | None] = {"paid_cents": paid}
        if paid >= int(instalment["amount_cents"] or 0):
            changes["status"] = "paid"
        store.adjust(
            "plan_instalment",
            instalment_code,
            changes,
            actor,
            action="instalment_paid",
            detail=f"{amount_cents} cents via {payment_code}",
        )
        siblings = store.all_records("plan_instalment", filters={"plan": plan["code"]})
        settled = all(
            row["status"] in ("paid", "waived")
            or (row["code"] == instalment_code and paid >= int(instalment["amount_cents"] or 0))
            for row in siblings
        )
        if settled and plan["status"] == "active":
            store.transition("payment_plan", str(plan["code"]), "completed", actor)
        return {
            "instalment": instalment_code,
            "payment": payment_code,
            "paid_cents": paid,
            "remaining_cents": int(instalment["amount_cents"] or 0) - paid,
            "plan_completed": settled,
        }


def plan_position(store: Store, plan_code: str, today: date) -> dict[str, object]:
    plan = store.get("payment_plan", plan_code)
    instalments = [
        {
            "code": row["code"],
            "sequence": row["sequence"],
            "due_on": row["due_on"],
            "amount_cents": row["amount_cents"],
            "paid_cents": row["paid_cents"],
            "status": row["status"],
            "overdue": row["status"] in ("due", "missed")
            and str(row["due_on"]) < today.isoformat(),
        }
        for row in store.all_records("plan_instalment", filters={"plan": plan_code})
    ]
    instalments.sort(key=lambda row: int(str(row["sequence"])))
    return {
        "plan": plan["code"],
        "invoice": plan["invoice"],
        "status": plan["status"],
        "total_cents": plan["total_cents"],
        "paid_cents": sum(int(str(row["paid_cents"])) for row in instalments),
        "overdue_instalments": [str(row["code"]) for row in instalments if row["overdue"]],
        "instalments": instalments,
    }


register("bank_transaction", Hooks(before_transition=_bank_before_transition))
