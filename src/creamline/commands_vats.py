"""Vat commands: summary, batch yield, make-sheet steps."""

from __future__ import annotations

from creamline.commands import (
    Context,
    code_arg,
    read_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_make_analytics import make_process_report
from creamline.domain_mass_balance import fat_recovery_report, mass_balance_report
from creamline.domain_vat_integrity import vat_integrity_report
from creamline.domain_vats import batch_yield, vats_summary, yield_variance
from creamline.domain_yield_reports import (
    curd_loss_by_stage,
    deviation_register,
    open_investigations,
    turnaround_report,
    whey_recovery,
)
from creamline.summaries import count_where

vats = area_commands("vats")


vats.summary("vats and batches by status, completed output", vats_summary)


@read_command("vats", "yield", "expected vs actual yield for one batch", args=(code_arg("batch"),))
def yield_(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return batch_yield(ctx.store.get("vat_batch", str(args["batch"])))


@read_command(
    "vats",
    "steps",
    "make steps for a sheet in sequence order",
    args=(code_arg("sheet", "make sheet code"),),
)
def steps(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    ctx.store.get("make_sheet", str(args["sheet"]))
    rows = ctx.store.all_records("make_step", filters={"sheet": str(args["sheet"])})
    rows.sort(key=lambda row: int(row["sequence"] or 0))
    return {
        "sheet": args["sheet"],
        "steps": [
            {
                "sequence": row["sequence"],
                "step": row["step_name"],
                "status": row["status"],
                "planned_minutes": row["planned_minutes"],
                "actual_minutes": row["actual_minutes"],
                "temperature_mdeg": row["temperature_mdeg"],
                "ph_milli": row["ph_milli"],
            }
            for row in rows
        ],
        "done": count_where(rows, "status", "done"),
        "total": len(rows),
    }


vats.period(
    "yield-variance", "completed-batch yield variance by style for a YYYY-MM period", yield_variance
)


vats.dated("open-investigations", "unclosed yield investigations by variance", open_investigations)

vats.period("curd-loss", "net curd loss by make stage", curd_loss_by_stage)

vats.period("whey-recovery", "whey disposition and residual fat", whey_recovery)

vats.period("deviation-register", "make deviations by step and severity", deviation_register)

vats.period("turnarounds", "vat turnaround downtime by vat", turnaround_report)

vats.period(
    "mass-balance",
    "accepted intake against completed vats: closure, yield, daily gaps",
    mass_balance_report,
)

vats.period(
    "fat-recovery",
    "fat and protein lost to whey against vat-milk solids, by style",
    fat_recovery_report,
)

vats.period(
    "make-analytics",
    "make sheets and steps for batches started in period: timing, sequence, readings",
    make_process_report,
)


vats.period(
    "vat-integrity",
    "vat integrity: batches, make steps, curd loss, whey, and turnarounds agreed",
    vat_integrity_report,
)
