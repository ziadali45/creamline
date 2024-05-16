"""Moulding commands: summary, brine check, immersions due."""

from __future__ import annotations

from datetime import date

from creamline.commands import Arg, Context, command
from creamline.declarations import Value
from creamline.domain_moulding import (
    BRINE_MAX_BP,
    BRINE_MIN_BP,
    immersion_due_on,
    moulding_summary,
)


@command("moulding", "summary", "read", "runs, wheels, brine, current immersions")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return moulding_summary(ctx.store)


@command(
    "moulding",
    "brine-check",
    "read",
    "is a brine batch fit to immerse in: band, status, reuses left",
    args=(Arg("brine", positional=True, required=True, help="brine batch code"),),
)
def brine_check(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    brine = ctx.store.get("brine_batch", str(args["brine"]))
    concentration = int(brine["concentration_bp"] or 0)
    reuses_left = int(brine["max_reuses"] or 0) - int(brine["reuse_count"] or 0)
    fit = (
        brine["status"] == "active"
        and BRINE_MIN_BP <= concentration <= BRINE_MAX_BP
        and reuses_left > 0
    )
    return {
        "brine": brine["code"],
        "status": brine["status"],
        "concentration_bp": concentration,
        "band_bp": [BRINE_MIN_BP, BRINE_MAX_BP],
        "reuses_left": reuses_left,
        "fit": fit,
    }


@command(
    "moulding",
    "immersions-due",
    "read",
    "immersed wheels whose planned removal date has arrived",
    args=(Arg("on", help="date YYYY-MM-DD, default today"),),
)
def immersions_due(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = str(args["on"] or date.today().isoformat())
    rows = ctx.store.all_records("brine_immersion", filters={"status": "immersed"})
    due = [
        {
            "code": row["code"],
            "run": row["run"],
            "due_on": immersion_due_on(row),
            "wheel_count": row["wheel_count"],
        }
        for row in rows
        if immersion_due_on(row) <= on
    ]
    return {"on": on, "due": due, "count": len(due)}
