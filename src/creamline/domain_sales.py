"""Sales domain rules: FEFO fulfilment, invoicing, payment balances.

Fulfilment is all-or-nothing: availability is checked across every
line before any lot is touched, then lots are consumed
first-expired-first-out and lines and order move together in one
transaction. Payments update the invoice balance and status in the
payment transaction; overpayment and payment against a void or
settled invoice are refused.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import date_of

if TYPE_CHECKING:
    from creamline.store import Store

OPEN_INVOICE_STATES = ("issued", "part_paid", "overdue")


def _line_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    order = store.find("sales_order", str(values.get("order")))
    if order is not None and order["status"] != "draft":
        raise conflict(
            "order_not_draft",
            f"order {values.get('order')!r} is {order['status']}; lines are added while draft",
        )


def _invoice_validate(store: Store, values: Record, existing: Record | None) -> None:
    issued, due = date_of(values.get("issued_on")), date_of(values.get("due_on"))
    if issued and due and due < issued:
        raise ValidationError("invoice_window", f"invoice due {due} before issued {issued}")
    if int(values.get("paid_cents") or 0) > int(values.get("amount_cents") or 0):
        raise ValidationError("invoice_overpaid", "paid amount exceeds invoice amount")
    if existing is None:
        customer = store.find("customer", str(values.get("customer")))
        if customer is not None and customer["status"] != "active":
            raise conflict(
                "customer_not_active",
                f"customer {values.get('customer')!r} is {customer['status']}",
            )


def _payment_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    invoice = store.find("invoice", str(values.get("invoice")))
    if invoice is None:
        return
    if invoice["status"] not in OPEN_INVOICE_STATES:
        raise conflict(
            "invoice_not_open",
            f"invoice {values.get('invoice')!r} is {invoice['status']}",
        )
    outstanding = int(invoice["amount_cents"] or 0) - int(invoice["paid_cents"] or 0)
    if int(values.get("amount_cents") or 0) > outstanding:
        raise conflict(
            "payment_exceeds_outstanding",
            f"payment {values.get('amount_cents')} cents exceeds outstanding "
            f"{outstanding} cents on invoice {values.get('invoice')!r}",
        )


def _payment_after_create(store: Store, record: Record, actor: str) -> None:
    invoice = store.get("invoice", str(record["invoice"]))
    paid = int(invoice["paid_cents"] or 0) + int(record["amount_cents"] or 0)
    status = "paid" if paid >= int(invoice["amount_cents"] or 0) else "part_paid"
    store.adjust(
        "invoice",
        str(record["invoice"]),
        {"paid_cents": paid, "status": status},
        actor,
        action="invoice_payment",
        detail=f"{record['amount_cents']} cents via {record['code']}; now {status}",
    )


def order_lines(store: Store, order_code: str) -> list[Record]:
    return store.all_records("order_line", filters={"order": order_code})


def order_total_cents(store: Store, order_code: str) -> int:
    return sum(
        int(row["units"] or 0) * int(row["unit_price_cents"] or 0)
        for row in order_lines(store, order_code)
        if row["status"] != "cancelled"
    )


def fulfil_order(store: Store, order_code: str, actor: str) -> dict[str, object]:
    """Allocate available lots FEFO to every pending line, atomically."""
    with store.transaction():
        order = store.get("sales_order", order_code)
        if order["status"] != "confirmed":
            raise conflict(
                "order_not_confirmed",
                f"order {order_code!r} is {order['status']}; confirm before fulfilment",
            )
        lines = [row for row in order_lines(store, order_code) if row["status"] == "pending"]
        if not lines:
            raise conflict("order_no_lines", f"order {order_code!r} has no pending lines")
        needed: dict[str, int] = defaultdict(int)
        for line in lines:
            needed[str(line["product_name"])] += int(line["units"] or 0)
        lots_by_product: dict[str, list[Record]] = {}
        for product, units in needed.items():
            lots = [
                row
                for row in store.all_records(
                    "finished_lot",
                    filters={"status": "available", "product_name": product},
                )
                if int(row["units"] or 0) > 0
            ]
            lots.sort(key=lambda row: (str(row["expires_on"]), str(row["code"])))
            available = sum(int(row["units"] or 0) for row in lots)
            if available < units:
                raise conflict(
                    "insufficient_stock",
                    f"product {product!r}: order needs {units} units, "
                    f"{available} available in finished lots",
                )
            lots_by_product[product] = lots
        allocations: list[dict[str, object]] = []
        for line in lines:
            remaining = int(line["units"] or 0)
            for lot in lots_by_product[str(line["product_name"])]:
                if not remaining:
                    break
                held = int(lot["units"] or 0)
                if not held:
                    continue
                taken = min(held, remaining)
                left = held - taken
                store.adjust(
                    "finished_lot",
                    str(lot["code"]),
                    {"units": left, "status": "shipped" if left == 0 else "available"},
                    actor,
                    action="lot_allocated",
                    detail=f"{taken} units to order {order_code}",
                )
                lot["units"] = left
                remaining -= taken
                allocations.append(
                    {
                        "line": line["code"],
                        "product_name": line["product_name"],
                        "lot": lot["code"],
                        "units": taken,
                        "expires_on": lot["expires_on"],
                    }
                )
            store.transition("order_line", str(line["code"]), "allocated", actor)
            store.transition("order_line", str(line["code"]), "shipped", actor)
        store.transition("sales_order", order_code, "fulfilled", actor)
    return {
        "order": order_code,
        "status": "fulfilled",
        "total_cents": order_total_cents(store, order_code),
        "allocations": allocations,
    }


def invoice_order(
    store: Store, order_code: str, invoice_code: str, issued_on: date, actor: str
) -> Record:
    with store.transaction():
        order = store.get("sales_order", order_code)
        if order["status"] != "fulfilled":
            raise conflict(
                "order_not_fulfilled",
                f"order {order_code!r} is {order['status']}; invoice after fulfilment",
            )
        existing = [
            row
            for row in store.all_records("invoice", filters={"order": order_code})
            if row["status"] != "void"
        ]
        if existing:
            raise conflict(
                "order_already_invoiced",
                f"order {order_code!r} already has invoice {existing[0]['code']!r}",
            )
        total = order_total_cents(store, order_code)
        if total <= 0:
            raise conflict("order_total_zero", f"order {order_code!r} totals zero cents")
        customer = store.get("customer", str(order["customer"]))
        due = issued_on + timedelta(days=int(customer["payment_terms_days"] or 0))
        return store.create(
            "invoice",
            invoice_code,
            {
                "customer": order["customer"],
                "order": order_code,
                "issued_on": issued_on.isoformat(),
                "due_on": due.isoformat(),
                "amount_cents": total,
                "paid_cents": 0,
            },
            actor,
        )


def receivables(store: Store, today: date) -> dict[str, object]:
    buckets = {"current": 0, "1_30_days": 0, "31_60_days": 0, "over_60_days": 0}
    rows: list[dict[str, object]] = []
    for invoice in store.all_records("invoice"):
        if invoice["status"] not in OPEN_INVOICE_STATES:
            continue
        outstanding = int(invoice["amount_cents"] or 0) - int(invoice["paid_cents"] or 0)
        if outstanding <= 0:
            continue
        due = date_of(invoice["due_on"]) or today
        overdue_days = (today - due).days
        bucket = (
            "current"
            if overdue_days <= 0
            else "1_30_days"
            if overdue_days <= 30
            else "31_60_days"
            if overdue_days <= 60
            else "over_60_days"
        )
        buckets[bucket] += outstanding
        rows.append(
            {
                "invoice": invoice["code"],
                "customer": invoice["customer"],
                "due_on": invoice["due_on"],
                "outstanding_cents": outstanding,
                "overdue_days": max(0, overdue_days),
                "bucket": bucket,
            }
        )
    rows.sort(key=lambda row: str(row["due_on"]))
    return {
        "as_of": today.isoformat(),
        "buckets_cents": buckets,
        "total_outstanding_cents": sum(buckets.values()),
        "invoices": rows,
    }


def sales_summary(store: Store, today: date) -> dict[str, object]:
    report = receivables(store, today)
    expenses = store.all_records("expense", filters={"status": "approved"})
    return merged_summary(
        store,
        {
            "outstanding_cents": report["total_outstanding_cents"],
            "approved_expenses_cents": sum(int(row["amount_cents"] or 0) for row in expenses),
        },
        customers="customer",
        orders="sales_order",
        invoices="invoice",
    )


register("order_line", Hooks(validate=_line_validate))
register("invoice", Hooks(validate=_invoice_validate))


def customer_statement(store: Store, customer_code: str, today: date) -> dict[str, object]:
    """One customer's invoices, payments, credits, and balance.

    Invoice amounts already reflect issued credit notes, so the
    outstanding balance is amount minus paid over open invoices;
    credits are listed for the paper trail, not double-counted.
    """
    customer = store.get("customer", customer_code)
    invoices = [
        row
        for row in store.all_records("invoice", filters={"customer": customer_code})
        if row["status"] != "void"
    ]
    invoice_codes = {str(row["code"]) for row in invoices}
    payments = [
        row
        for row in store.all_records("payment", filters={"status": "recorded"})
        if str(row["invoice"]) in invoice_codes
    ]
    credits = [
        row
        for row in store.all_records("credit_note", filters={"status": "issued"})
        if str(row["invoice"]) in invoice_codes
    ]
    open_rows = [row for row in invoices if row["status"] in OPEN_INVOICE_STATES]
    outstanding = sum(
        int(row["amount_cents"] or 0) - int(row["paid_cents"] or 0) for row in open_rows
    )
    overdue = [
        row
        for row in open_rows
        if (date_of(row["due_on"]) or today) < today
        and int(row["amount_cents"] or 0) > int(row["paid_cents"] or 0)
    ]
    return {
        "customer": customer["code"],
        "as_of": today.isoformat(),
        "invoices": [
            {
                "code": row["code"],
                "issued_on": row["issued_on"],
                "due_on": row["due_on"],
                "amount_cents": row["amount_cents"],
                "paid_cents": row["paid_cents"],
                "outstanding_cents": int(row["amount_cents"] or 0) - int(row["paid_cents"] or 0),
                "status": row["status"],
            }
            for row in sorted(invoices, key=lambda row: str(row["issued_on"]))
        ],
        "payments_cents": sum(int(row["amount_cents"] or 0) for row in payments),
        "credits_issued_cents": sum(int(row["amount_cents"] or 0) for row in credits),
        "outstanding_cents": outstanding,
        "overdue_invoices": [str(row["code"]) for row in overdue],
        "overdue_cents": sum(
            int(row["amount_cents"] or 0) - int(row["paid_cents"] or 0) for row in overdue
        ),
    }


register("payment", Hooks(validate=_payment_validate, after_create=_payment_after_create))


WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def _standing_order_validate(store: Store, values: Record, existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError(
            "standing_order_window",
            f"standing order ends {ends} before it starts {starts}",
        )
    if existing is None:
        customer = store.find("customer", str(values.get("customer")))
        if customer is not None and customer["status"] != "active":
            raise conflict(
                "customer_not_active",
                f"customer {values.get('customer')!r} is {customer['status']}",
            )


def standing_orders_due(store: Store, on: date) -> list[dict[str, object]]:
    """Active standing orders whose weekday and window cover a date."""
    weekday = WEEKDAYS[on.weekday()]
    rows: list[dict[str, object]] = []
    for row in store.all_records("standing_order", filters={"status": "active"}):
        if row["weekday"] != weekday:
            continue
        starts = date_of(row["starts_on"])
        ends = date_of(row["ends_on"])
        if starts and on < starts:
            continue
        if ends and on > ends:
            continue
        rows.append(
            {
                "code": row["code"],
                "customer": row["customer"],
                "product_name": row["product_name"],
                "units": row["units"],
                "unit_price_cents": row["unit_price_cents"],
                "value_cents": int(row["units"] or 0) * int(row["unit_price_cents"] or 0),
            }
        )
    return sorted(rows, key=lambda row: str(row["code"]))


def generate_standing_order(
    store: Store, standing_code: str, order_code: str, on: date, actor: str
) -> dict[str, object]:
    """Create one draft order from a standing order due on a date."""
    with store.transaction():
        standing = store.get("standing_order", standing_code)
        due = {str(row["code"]) for row in standing_orders_due(store, on)}
        if standing_code not in due:
            raise conflict(
                "standing_order_not_due",
                f"standing order {standing_code!r} is {standing['status']} "
                f"for {standing['weekday']}s; not due on {on} "
                f"({WEEKDAYS[on.weekday()]})",
            )
        if store.find("sales_order", order_code) is not None:
            raise conflict("order_code_taken", f"sales order {order_code!r} already exists")
        store.create(
            "sales_order",
            order_code,
            {
                "customer": standing["customer"],
                "ordered_on": on.isoformat(),
                "notes": f"generated from standing order {standing_code}",
            },
            actor,
        )
        store.create(
            "order_line",
            f"{order_code}-line-1",
            {
                "order": order_code,
                "product_name": standing["product_name"],
                "units": standing["units"],
                "unit_price_cents": standing["unit_price_cents"],
            },
            actor,
        )
        return {
            "standing_order": standing_code,
            "order": order_code,
            "ordered_on": on.isoformat(),
            "value_cents": int(standing["units"] or 0) * int(standing["unit_price_cents"] or 0),
        }


register("standing_order", Hooks(validate=_standing_order_validate))
