"""Operations commands: summary, maintenance due, CIP check, utility costs."""

from __future__ import annotations

from creamline.commands import (
    ON_ARG,
    Arg,
    Context,
    code_arg,
    date_value,
    read_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_calibration_analytics import calibration_analytics_report
from creamline.domain_cip_analytics import chemical_efficiency_report, validation_trend_report
from creamline.domain_cip_reports import (
    alarm_register,
    recipe_register,
    stock_check_report,
    validation_report,
    water_reuse_report,
)
from creamline.domain_energy import energy_cost
from creamline.domain_operations import (
    calibration_status,
    cip_failures,
    labour_cost,
    maintenance_due,
    operations_summary,
)
from creamline.domain_operations_flow import operations_flow_report
from creamline.domain_operations_plant import (
    boiler_report,
    chemical_stock_report,
    downtime_report,
)
from creamline.summaries import grouped_by, pick
from creamline.units import parse_date

operations = area_commands("operations")


operations.summary(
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
        **pick(record, "equipment", "status"),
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
    grouped = grouped_by(
        ctx.store.all_records("utility_reading", filters={"status": "recorded"}),
        "utility",
        where=lambda row: (
            (not start or str(row["reading_on"]) >= start.isoformat())
            and (not end or str(row["reading_on"]) <= end.isoformat())
        ),
    )
    totals = {
        utility: {
            "quantity": sum(int(row["quantity"] or 0) for row in rows),
            "cost_cents": sum(int(row["cost_cents"] or 0) for row in rows),
        }
        for utility, rows in grouped.items()
    }
    return {
        "from": start.isoformat() if start else None,
        "to": end.isoformat() if end else None,
        "utilities": totals,
        "total_cost_cents": sum(b["cost_cents"] for b in totals.values()),
    }


operations.period(
    "labour-cost", "worked-shift minutes and cost per person for a YYYY-MM period", labour_cost
)


operations.dated(
    "calibration-status",
    "equipment with overdue, failed, or missing calibration",
    calibration_status,
)

operations.period(
    "calibration-analytics",
    "calibration results, providers, cover and lateness for a period",
    calibration_analytics_report,
)


operations.period(
    "energy-cost",
    "contract-priced utility usage, standing charges, and variance for a YYYY-MM period",
    energy_cost,
)


operations.on(
    "chemical-stock", "remaining CIP chemical per lot with expiry warnings", chemical_stock_report
)


operations.period(
    "downtime-report", "closed stoppage minutes and lost production for a period", downtime_report
)


operations.window(
    "boiler-flags",
    "boiler logs outside pressure and water-level bands in a window",
    "flags",
    boiler_report,
    default_days=30,
)


operations.period("cip-validation", "CIP validation pass rates by circuit", validation_report)

operations.dated("cip-alarms", "CIP alarms, uncleared critical first", alarm_register)

operations.period(
    "chemical-stock-checks", "chemical counts against the dose ledger", stock_check_report
)

operations.period(
    "water-reuse", "recovered rinse water accounting by equipment", water_reuse_report
)

operations.dated("cip-recipes", "active CIP recipes and latest validation", recipe_register)

operations.period(
    "validation-trend", "CIP validation pass trend, failure modes, streaks", validation_trend_report
)

operations.period(
    "chemical-efficiency",
    "CIP dose intensity, active chemical, shrinkage, recovery, alarms",
    chemical_efficiency_report,
)

operations.period(
    "operations-flow",
    "maintenance, downtime, CIP, alarm, and boiler flow",
    operations_flow_report,
)
