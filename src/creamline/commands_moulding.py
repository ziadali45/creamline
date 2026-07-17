"""Moulding commands: summary, brine check, immersions due."""

from __future__ import annotations

from creamline.commands import (
    ON_ARG,
    Context,
    code_arg,
    date_value,
    read_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_brine_analytics import brine_management_report
from creamline.domain_moulding import (
    BRINE_MAX_BP,
    BRINE_MIN_BP,
    brine_health,
    immersion_due_on,
    in_brine_band,
    moulding_summary,
    reuses_remaining,
)
from creamline.domain_moulding_analytics import moulding_yield_report
from creamline.domain_moulding_integrity import moulding_integrity_report
from creamline.summaries import pick

moulding = area_commands("moulding")


moulding.summary("runs, wheels, brine, current immersions", moulding_summary)


@read_command(
    "moulding",
    "brine-check",
    "is a brine batch fit to immerse in: band, status, reuses left",
    args=(code_arg("brine", "brine batch code"),),
)
def brine_check(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    brine = ctx.store.get("brine_batch", str(args["brine"]))
    concentration = int(brine["concentration_bp"] or 0)
    reuses_left = reuses_remaining(brine)
    fit = brine["status"] == "active" and in_brine_band(concentration) and reuses_left > 0
    return {
        "brine": brine["code"],
        "status": brine["status"],
        "concentration_bp": concentration,
        "band_bp": [BRINE_MIN_BP, BRINE_MAX_BP],
        "reuses_left": reuses_left,
        "fit": fit,
    }


@read_command(
    "moulding",
    "immersions-due",
    "immersed wheels whose planned removal date has arrived",
    args=(ON_ARG,),
)
def immersions_due(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args).isoformat()
    rows = ctx.store.all_records("brine_immersion", filters={"status": "immersed"})
    due = [
        {
            **pick(row, "code", "run"),
            "due_on": immersion_due_on(row),
            "wheel_count": row["wheel_count"],
        }
        for row in rows
        if immersion_due_on(row) <= on
    ]
    return {"on": on, "due": due, "count": len(due)}


moulding.report(
    "brine-health", "latest brine test per tank with salt needed to restore target", brine_health
)

moulding.period(
    "brine-management",
    "brine tank life, test cadence, corrections and reuse forecast",
    brine_management_report,
)

moulding.period(
    "yield-analytics",
    "batch capture, trim, press load, brine coverage and wheel rejects",
    moulding_yield_report,
)


moulding.period(
    "moulding-integrity",
    "moulding integrity: runs, press cycles, brine, and immersions agreed",
    moulding_integrity_report,
)
