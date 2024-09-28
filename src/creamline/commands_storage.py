"""Storage commands: summary, fill from intake, silo transfer, expiry."""

from __future__ import annotations

from datetime import date

from creamline.commands import (
    ON_ARG,
    Arg,
    Context,
    date_value,
    read_command,
    summary_command,
    within_days_arg,
    within_days_value,
    write_command,
)
from creamline.declarations import Value
from creamline.domain_storage import (
    complete_transfer,
    culture_lineage,
    expiring_inputs,
    storage_summary,
)

_CODE = Arg("code", required=True, help="transfer code")
_VOLUME = Arg("volume-ml", "int", required=True, help="millilitres to move")


def _on(args: dict[str, Value]) -> str:
    return date_value(args).isoformat()


summary_command("storage", "silo levels and utilisation, runs, cultures", storage_summary)


@write_command(
    "storage",
    "fill",
    "move accepted intake milk into a silo as a completed transfer",
    args=(
        _CODE,
        Arg("silo", required=True, help="destination silo code"),
        Arg("intake", required=True, help="accepted intake code"),
        _VOLUME,
        ON_ARG,
    ),
)
def fill(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = complete_transfer(
        ctx.store,
        str(args["code"]),
        {
            "to_silo": str(args["silo"]),
            "intake": str(args["intake"]),
            "volume_ml": int(args["volume-ml"] or 0),
            "transferred_on": _on(args),
        },
        ctx.actor.name,
    )
    silo = ctx.store.get("silo", str(args["silo"]))
    return {
        "transfer": record["code"],
        "status": record["status"],
        "silo": silo["code"],
        "current_ml": silo["current_ml"],
        "capacity_ml": silo["capacity_ml"],
    }


@write_command(
    "storage",
    "transfer",
    "move milk between silos as a completed transfer",
    args=(
        _CODE,
        Arg("from-silo", required=True, help="source silo code"),
        Arg("to-silo", required=True, help="destination silo code"),
        _VOLUME,
        ON_ARG,
    ),
)
def transfer(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = complete_transfer(
        ctx.store,
        str(args["code"]),
        {
            "from_silo": str(args["from-silo"]),
            "to_silo": str(args["to-silo"]),
            "volume_ml": int(args["volume-ml"] or 0),
            "transferred_on": _on(args),
        },
        ctx.actor.name,
    )
    return {
        "transfer": record["code"],
        "status": record["status"],
        "from_current_ml": ctx.store.get("silo", str(args["from-silo"]))["current_ml"],
        "to_current_ml": ctx.store.get("silo", str(args["to-silo"]))["current_ml"],
    }


@read_command(
    "storage",
    "expiring-inputs",
    "active cultures and rennet expiring within a window",
    args=(within_days_arg(30),),
)
def expiring(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    within = within_days_value(args, 30)
    return expiring_inputs(ctx.store, date.today(), within)


@read_command(
    "storage",
    "culture-lineage",
    "propagation ancestry, generation, and descendants of a culture",
    args=(Arg("culture", positional=True, required=True, help="starter culture code"),),
)
def lineage(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return culture_lineage(ctx.store, str(args["culture"]))
