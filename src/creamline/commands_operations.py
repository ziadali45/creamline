"""Operations commands: summary, maintenance due, CIP check, utility costs."""

from __future__ import annotations

from datetime import date

from creamline.commands import (
    ON_ARG,
    PERIOD_ARG,
    Arg,
    Context,
    code_arg,
    date_value,
    read_command,
    summary_command,
    window_command,
)
from creamline.declarations import Value
from creamline.domain_energy import energy_cost
from creamline.domain_operations import (
    calibration_status,
    cip_failures,
    labour_cost,
    maintenance_due,
    operations_summary,
)
from creamline.domain_operations_plant import (
    boiler_report,
    chemical_stock_report,
    downtime_report,
)
from creamline.units import parse_date

summary_command(
    "operations",
    "equipment, maintenance due, CIP compliance, utilities, shifts today",
    operations_summary,
    dated=True,
)


@read_command(
    "operations", "maintenance-due", "pending maintenance due on or before a date", args=(ON_ARG,)
)
def due(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    rows = maintenance_due(ctx.store, on)
    return {"on": on.isoformat(), "tasks": rows, "count": len(rows)}


@read_command(
    "operations",
    "cip-check",
    "compliance bands one CIP cycle misses, named",
    args=(code_arg("cycle", "cip cycle code"),),
)
def cip_check(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.get("cip_cycle", str(args["cycle"]))
    failures = cip_failures(record)
    return {
        "cycle": record["code"],
        "equipment": record["equipment"],
        "status": record["status"],
        "compliant": not failures,
        "failures": failures,
    }


@read_command(
    "operations",
    "utility-costs",
    "utility quantity and cost totals between two dates",
    args=(
        Arg("from", help="first reading date YYYY-MM-DD, default unbounded"),
        Arg("to", help="last reading date YYYY-MM-DD, default unbounded"),
    ),
)
def utility_costs(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    start = parse_date(str(args["from"]), "from") if args.get("from") else None
    end = parse_date(str(args["to"]), "to") if args.get("to") else None
    totals: dict[str, dict[str, int]] = {}
    for row in ctx.store.all_records("utility_reading", filters={"status": "recorded"}):
        reading_on = str(row["reading_on"])
        if start and reading_on < start.isoformat():
            continue
        if end and reading_on > end.isoformat():
            continue
        bucket = totals.setdefault(str(row["utility"]), {"quantity": 0, "cost_cents": 0})
        bucket["quantity"] += int(row["quantity"] or 0)
        bucket["cost_cents"] += int(row["cost_cents"] or 0)
    return {
        "from": start.isoformat() if start else None,
        "to": end.isoformat() if end else None,
        "utilities": totals,
        "total_cost_cents": sum(b["cost_cents"] for b in totals.values()),
    }


@read_command(
    "operations",
    "labour-cost",
    "worked-shift minutes and cost per person for a YYYY-MM period",
    args=(PERIOD_ARG,),
)
def labour(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return labour_cost(ctx.store, str(args["period"]))


@read_command(
    "operations", "calibration-status", "equipment with overdue, failed, or missing calibration"
)
def calibration(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return calibration_status(ctx.store, date.today())


@read_command(
    "operations",
    "energy-cost",
    "contract-priced utility usage, standing charges, and variance for a YYYY-MM period",
    args=(PERIOD_ARG,),
)
def energy(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return energy_cost(ctx.store, str(args["period"]))


@read_command(
    "operations",
    "chemical-stock",
    "remaining CIP chemical per lot with expiry warnings",
    args=(ON_ARG,),
)
def chemical_stock(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return chemical_stock_report(ctx.store, date_value(args))


@read_command(
    "operations",
    "downtime-report",
    "closed stoppage minutes and lost production for a period",
    args=(PERIOD_ARG,),
)
def downtime(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return downtime_report(ctx.store, str(args["period"]))


window_command(
    "operations",
    "boiler-flags",
    "boiler logs outside pressure and water-level bands in a window",
    "flags",
    boiler_report,
    default_days=30,
)
