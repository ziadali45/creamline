"""Negotiated discounts, governed price moves, targets, credit terms.

A discount agreement is the one active deal for a customer and
product, so invoicing never has to choose between two. A price
change is proposed against the price actually in force, approved
by a second actor, and applying it creates the new price entry
atomically. Targets are measured against invoices, and credit
exposure against open balances, never against intentions.
"""

from __future__ import annotations

from creamline.declarations import Record, Value
from creamline.domain_commercial import current_price
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of, period_bounds


def _product_key(values: dict[str, Value] | Record) -> str:
    return str(values.get("product_name") or "").strip().lower()


def _discount_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError("discount_window", f"discount ends {ends} before it starts {starts}")
    customer = store.get("customer", str(values.get("customer")))
    if customer["status"] == "archived":
        raise conflict(
            "discount_archived_customer",
            f"customer {customer['code']!r} is archived; no new discount",
        )
    if values.get("status") != "active" or starts is None or ends is None:
        return
    own = str(existing["code"]) if existing else ""
    product = _product_key(values)
    for row in store.all_records(
        "discount_agreement",
        filters={"customer": values.get("customer"), "status": "active"},
    ):
        if str(row["code"]) == own:
            continue
        other = _product_key(row)
        if product and other and product != other:
            continue
        if str(row["starts_on"]) <= ends.isoformat() and starts.isoformat() <= str(row["ends_on"]):
            raise conflict(
                "discount_already_active",
                f"agreement {row['code']!r} already discounts "
                f"{other or 'the whole range'} for {values.get('customer')} "
                "in that window",
            )


def _discount_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "active":
        _discount_validate(store, {**record, "status": "active"}, record)


def _price_change_validate(store: Store, values: dict[str, Value]) -> None:
    current = int(values.get("current_price_cents") or 0)
    proposed = int(values.get("proposed_price_cents") or 0)
    if proposed == current:
        raise ValidationError(
            "price_change_no_move",
            f"proposed price {proposed} equals the current price; nothing to approve",
        )
    in_force = current_price(store, str(values.get("product_name")), str(values.get("channel")))
    if in_force is None and current != 0:
        raise conflict(
            "price_change_stale_current",
            f"no active price for {values.get('product_name')} on "
            f"{values.get('channel')}; state current as 0, not {current}",
        )
    if in_force is not None and in_force != current:
        raise conflict(
            "price_change_stale_current",
            f"active price is {in_force} cents, not the stated {current}; "
            "rebase the request on the price in force",
        )


def _price_change_after(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "applied":
        return
    entry_code = f"{record['code']}-entry"
    store.create(
        "price_entry",
        entry_code,
        {
            "product_name": record["product_name"],
            "channel": record["channel"],
            "price_cents": record["proposed_price_cents"],
            "effective_from": record["effective_from"],
        },
        actor,
    )
    store.transition("price_entry", entry_code, "active", actor)


def _target_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    if values.get("status") != "confirmed":
        return
    own = str(existing["code"]) if existing else ""
    rivals = [
        row
        for row in store.all_records(
            "sales_target",
            filters={
                "channel": values.get("channel"),
                "period": values.get("period"),
                "status": "confirmed",
            },
        )
        if str(row["code"]) != own
    ]
    if rivals:
        raise conflict(
            "sales_target_already_confirmed",
            f"target {rivals[0]['code']!r} already confirms "
            f"{values.get('channel')} for {values.get('period')}",
        )


def _target_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "confirmed":
        _target_validate(store, {**record, "status": "confirmed"}, record)


def _terms_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    discount = int(values.get("early_payment_discount_bp") or 0)
    window = int(values.get("early_window_days") or 0)
    terms_days = int(values.get("payment_terms_days") or 0)
    if discount and not window:
        raise ValidationError(
            "terms_early_window_missing",
            "an early-payment discount needs an early window in days",
        )
    if discount and window >= terms_days:
        raise ValidationError(
            "terms_early_window_too_wide",
            f"early window {window}d is not inside {terms_days}d terms; "
            "every payment would count as early",
        )
    if values.get("status") not in (None, "active"):
        return
    own = str(existing["code"]) if existing else ""
    rivals = [
        row
        for row in store.all_records(
            "customer_terms",
            filters={"customer": values.get("customer"), "status": "active"},
        )
        if str(row["code"]) != own
    ]
    if rivals:
        raise conflict(
            "customer_terms_already_active",
            f"terms {rivals[0]['code']!r} already govern "
            f"{values.get('customer')}; close or suspend them first",
        )


def _terms_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "active":
        _terms_validate(store, {**record, "status": "active"}, record)


register(
    "discount_agreement",
    validate=_discount_validate,
    before_transition=_discount_transition,
)
register(
    "price_change_request",
    validate_create=_price_change_validate,
    after_transition=_price_change_after,
)
register(
    "sales_target",
    validate=_target_validate,
    before_transition=_target_transition,
)
register(
    "customer_terms",
    validate=_terms_validate,
    before_transition=_terms_transition,
)
