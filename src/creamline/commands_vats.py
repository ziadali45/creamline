"""Vat commands: summary, batch yield, make-sheet steps."""

from __future__ import annotations

from creamline.commands import Arg, Context, read_command, summary_command
from creamline.declarations import Value
from creamline.domain_vats import batch_yield, vats_summary, yield_variance

summary_command("vats", "vats and batches by status, completed output", vats_summary)


@read_command(
    "vats",
    "yield",
    "expected vs actual yield for one batch",
    args=(Arg("batch", positional=True, required=True, help="batch code"),),
)
def yield_(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return batch_yield(ctx.store.get("vat_batch", str(args["batch"])))


@read_command(
    "vats",
    "steps",
    "make steps for a sheet in sequence order",
    args=(Arg("sheet", positional=True, required=True, help="make sheet code"),),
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
        "done": sum(1 for row in rows if row["status"] == "done"),
        "total": len(rows),
    }


@read_command(
    "vats",
    "yield-variance",
    "completed-batch yield variance by style for a YYYY-MM period",
    args=(Arg("period", positional=True, required=True, help="period as YYYY-MM"),),
)
def variance(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return yield_variance(ctx.store, str(args["period"]))
