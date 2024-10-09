"""Payment plans: instalment schedules against one invoice.

Split from finance at the plan seam: finance keeps credit
notes, VAT, and bank matching; a plan snapshots the invoice
outstanding balance, splits it exactly across instalments
(remainder to the earliest), and paying an instalment creates
a real payment so the invoice balance rules stay in one place.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline.domain_sales import OPEN_INVOICE_STATES
from creamline.errors import conflict

if TYPE_CHECKING:
    from creamline.store import Store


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
