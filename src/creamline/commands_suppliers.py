"""Supplier commands: summary, contract pricing, expiry watch, slots."""

from __future__ import annotations

from datetime import date

from creamline.commands import Arg, Context, command
from creamline.declarations import Value
from creamline.domain_suppliers import (
    active_contract,
    expiring_contracts,
    price_cents_per_litre,
    suppliers_summary,
)
from creamline.errors import ValidationError
from creamline.units import format_cents, parse_date


@command("suppliers", "summary", "read", "suppliers, contracts, and slots by status")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return suppliers_summary(ctx.store)


@command(
    "suppliers",
    "contract-price",
    "read",
    "exact per-litre price for a composition under the covering contract",
    args=(
        Arg("supplier", required=True, help="supplier code"),
        Arg("on", help="date YYYY-MM-DD, default today"),
        Arg("fat-bp", "int", required=True, help="fat basis points"),
        Arg("protein-bp", "int", required=True, help="protein basis points"),
    ),
)
def contract_price(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = parse_date(str(args["on"]), "on") if args["on"] else date.today()
    contract = active_contract(ctx.store, str(args["supplier"]), on)
    if contract is None:
        raise ValidationError(
            "no_contract",
            f"supplier {args['supplier']!r} has no approved/active contract covering {on}",
        )
    price = price_cents_per_litre(contract, int(args["fat-bp"] or 0), int(args["protein-bp"] or 0))
    return {
        "supplier": args["supplier"],
        "contract": contract["code"],
        "on": on.isoformat(),
        "fat_bp": args["fat-bp"],
        "protein_bp": args["protein-bp"],
        "price_cents_per_litre": price,
        "price_per_litre": format_cents(price),
    }


@command(
    "suppliers",
    "expiring-contracts",
    "read",
    "approved/active contracts ending within a window",
    args=(Arg("within-days", "int", default=30, help="horizon in days"),),
)
def expiring(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    within = int(args["within-days"]) if args["within-days"] is not None else 30
    rows = expiring_contracts(ctx.store, date.today(), within)
    return {
        "within_days": within,
        "contracts": [
            {
                "code": row["code"],
                "supplier": row["supplier"],
                "ends_on": row["ends_on"],
                "status": row["status"],
            }
            for row in rows
        ],
        "count": len(rows),
    }


@command(
    "suppliers",
    "slots",
    "read",
    "active delivery slots, optionally per supplier",
    args=(Arg("supplier", help="supplier code filter"),),
)
def slots(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    filters: dict[str, Value] = {"status": "active"}
    if args["supplier"]:
        filters["supplier"] = str(args["supplier"])
    rows = ctx.store.all_records("delivery_slot", filters=filters)
    rows.sort(key=lambda row: (str(row["weekday"]), str(row["window_start"])))
    return {
        "slots": [
            {
                "code": row["code"],
                "supplier": row["supplier"],
                "weekday": row["weekday"],
                "window": f"{row['window_start']}-{row['window_end']}",
                "capacity_ml": row["capacity_ml"],
            }
            for row in rows
        ],
        "count": len(rows),
    }
