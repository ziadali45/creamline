"""Storage commands: summary, fill from intake, silo transfer, expiry."""

from __future__ import annotations

from datetime import date

from creamline.commands import Arg, Context, command
from creamline.declarations import Value
from creamline.domain_storage import expiring_inputs, storage_summary


@command("storage", "summary", "read", "silo levels and utilisation, runs, cultures")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return storage_summary(ctx.store)


@command(
    "storage",
    "fill",
    "write",
    "move accepted intake milk into a silo as a completed transfer",
    args=(
        Arg("code", required=True, help="transfer code"),
        Arg("silo", required=True, help="destination silo code"),
        Arg("intake", required=True, help="accepted intake code"),
        Arg("volume-ml", "int", required=True, help="millilitres to move"),
        Arg("on", help="date YYYY-MM-DD, default today"),
    ),
)
def fill(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    with ctx.store.transaction():
        ctx.store.create(
            "silo_transfer",
            str(args["code"]),
            {
                "to_silo": str(args["silo"]),
                "intake": str(args["intake"]),
                "volume_ml": int(args["volume-ml"] or 0),
                "transferred_on": str(args["on"] or date.today().isoformat()),
            },
            ctx.actor.name,
        )
        record = ctx.store.transition(
            "silo_transfer", str(args["code"]), "completed", ctx.actor.name
        )
    silo = ctx.store.get("silo", str(args["silo"]))
    return {
        "transfer": record["code"],
        "status": record["status"],
        "silo": silo["code"],
        "current_ml": silo["current_ml"],
        "capacity_ml": silo["capacity_ml"],
    }


@command(
    "storage",
    "transfer",
    "write",
    "move milk between silos as a completed transfer",
    args=(
        Arg("code", required=True, help="transfer code"),
        Arg("from-silo", required=True, help="source silo code"),
        Arg("to-silo", required=True, help="destination silo code"),
        Arg("volume-ml", "int", required=True, help="millilitres to move"),
        Arg("on", help="date YYYY-MM-DD, default today"),
    ),
)
def transfer(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    with ctx.store.transaction():
        ctx.store.create(
            "silo_transfer",
            str(args["code"]),
            {
                "from_silo": str(args["from-silo"]),
                "to_silo": str(args["to-silo"]),
                "volume_ml": int(args["volume-ml"] or 0),
                "transferred_on": str(args["on"] or date.today().isoformat()),
            },
            ctx.actor.name,
        )
        record = ctx.store.transition(
            "silo_transfer", str(args["code"]), "completed", ctx.actor.name
        )
    return {
        "transfer": record["code"],
        "status": record["status"],
        "from_current_ml": ctx.store.get("silo", str(args["from-silo"]))["current_ml"],
        "to_current_ml": ctx.store.get("silo", str(args["to-silo"]))["current_ml"],
    }


@command(
    "storage",
    "expiring-inputs",
    "read",
    "active cultures and rennet expiring within a window",
    args=(Arg("within-days", "int", default=30, help="horizon in days"),),
)
def expiring(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    within = int(args["within-days"]) if args["within-days"] is not None else 30
    return expiring_inputs(ctx.store, date.today(), within)
