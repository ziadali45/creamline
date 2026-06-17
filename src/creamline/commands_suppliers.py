"""Supplier commands: summary, contract pricing, expiry watch, slots."""

from __future__ import annotations

from creamline.commands import (
    ON_ARG,
    PERIOD_ARG,
    Arg,
    Context,
    date_value,
    read_command,
    write_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_milk_payment import build_payment_run
from creamline.domain_milk_payment_reports import (
    bonus_ledger,
    deduction_register,
    payment_run_detail,
    supplier_payment_history,
    unpaid_runs,
)
from creamline.domain_supplier_integrity import supplier_integrity_report
from creamline.domain_supplier_reports import supplier_statement_report
from creamline.domain_supplier_statements import price_schedule_report
from creamline.domain_suppliers import (
    active_contract,
    expiring_contracts,
    price_cents_per_litre,
    supplier_scorecard,
    suppliers_summary,
)
from creamline.errors import ValidationError
from creamline.summaries import pick
from creamline.units import format_cents

suppliers = area_commands("suppliers")


suppliers.summary("suppliers, contracts, and slots by status", suppliers_summary)


@read_command(
    "suppliers",
    "contract-price",
    "exact per-litre price for a composition under the covering contract",
    args=(
        Arg("supplier", required=True, help="supplier code"),
        ON_ARG,
        Arg("fat-bp", "int", required=True, help="fat basis points"),
        Arg("protein-bp", "int", required=True, help="protein basis points"),
    ),
)
def contract_price(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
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


suppliers.window(
    "expiring-contracts",
    "approved/active contracts ending within a window",
    "contracts",
    expiring_contracts,
    default_days=30,
)


@read_command(
    "suppliers",
    "slots",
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
                **pick(row, "code", "supplier", "weekday"),
                "window": f"{row['window_start']}-{row['window_end']}",
                "capacity_ml": row["capacity_ml"],
            }
            for row in rows
        ],
        "count": len(rows),
    }


suppliers.period(
    "scorecard", "per-supplier intake quality for a YYYY-MM period", supplier_scorecard
)


@write_command(
    "suppliers",
    "build-payment-run",
    "build the draft milk payment run for a YYYY-MM period",
    args=(PERIOD_ARG,),
)
def build_run(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return build_payment_run(ctx.store, str(args["period"]), ctx.actor.name)


suppliers.code(
    "payment-run",
    "one payment run with lines, deduction share, advice state",
    "run",
    payment_run_detail,
)

suppliers.code(
    "payment-history",
    "every payment line for one supplier, paid and outstanding",
    "supplier",
    supplier_payment_history,
)

suppliers.period(
    "deduction-register", "quality deductions by reason and status", deduction_register
)

suppliers.period("bonus-ledger", "volume bonuses with threshold attainment", bonus_ledger)

suppliers.dated("unpaid-runs", "draft and approved payment runs awaiting payment", unpaid_runs)

suppliers.on(
    "price-schedules",
    "current approved price schedule per supplier, expiry watch, gaps",
    price_schedule_report,
)

suppliers.period(
    "supplier-statements",
    "statements reconciled to payment lines, levies, and forecasts",
    supplier_statement_report,
)


suppliers.period(
    "supplier-integrity",
    "contracts, schedules, slots, renewals, and payment agreed",
    supplier_integrity_report,
)
