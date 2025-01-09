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

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of

OPEN_INVOICE_STATES = ("issued", "part_paid", "overdue")


def _line_validate(store: Store, values: Record) -> None:
    order = store.find("sales_order", str(values.get("order")))
    if order is not None:
        require_status(order, "draft", "order_not_draft", "lines are added while draft")


def _invoice_validate(store: Store, values: Record, existing: Record | None) -> None:
    issued, due = date_of(values.get("issued_on")), date_of(values.get("due_on"))
    if issued and due and due < issued:
        raise ValidationError("invoice_window", f"invoice due {due} before issued {issued}")
    if int(values.get("paid_cents") or 0) > int(values.get("amount_cents") or 0):
        raise ValidationError("invoice_overpaid", "paid amount exceeds invoice amount")
    if existing is None:
        customer = store.find("customer", str(values.get("customer")))
        if customer is not None:
            require_status(customer, "active", "customer_not_active")


def _payment_validate(store: Store, values: Record) -> None:
    invoice = store.find("invoice", str(values.get("invoice")))
    if invoice is None:
        return
    require_status(invoice, OPEN_INVOICE_STATES, "invoice_not_open")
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
        "invoice_payment",
        f"{record['amount_cents']} cents via {record['code']}; now {status}",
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
        require_status(order, "confirmed", "order_not_confirmed", "confirm before fulfilment")
        lines = [row for row in order_lines(store, order_code) if row["status"] == "pending"]
        if not lines:
            raise conflict("order_no_lines", f"order {order_code!r} has no pending lines")
        needed: dict[str, int] = defaultdict(int)
        for line in lines:
            needed[str(line["product_name"])] += int(line["units"] or 0)
        lots_by_product: dict[str, list[Record]] = {product: [] for product in needed}
        for row in store.all_records("finished_lot", filters={"status": "available"}):
            if str(row["product_name"]) in lots_by_product and int(row["units"] or 0) > 0:
                lots_by_product[str(row["product_name"])].append(row)
        for product, units in needed.items():
            lots = lots_by_product[product]
            lots.sort(key=lambda row: (str(row["expires_on"]), str(row["code"])))
            available = sum(int(row["units"] or 0) for row in lots)
            if available < units:
                raise conflict(
                    "insufficient_stock",
                    f"product {product!r}: order needs {units} units, "
                    f"{available} available in finished lots",
                )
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
                    "lot_allocated",
                    f"{taken} units to order {order_code}",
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
        require_status(order, "fulfilled", "order_not_fulfilled", "invoice after fulfilment")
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


register("order_line", validate_create=_line_validate)
register("invoice", validate=_invoice_validate)


register("payment", validate_create=_payment_validate, after_create=_payment_after_create)
