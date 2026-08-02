"""Storage commands: summary, fill from intake, silo transfer, expiry."""

from __future__ import annotations

from datetime import date

from creamline.commands import (
    ON_ARG,
    Arg,
    Context,
    date_value,
    read_command,
    within_days_arg,
    within_days_value,
    write_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_culture_analytics import culture_propagation_report
from creamline.domain_input_expiry import input_expiry_report
from creamline.domain_storage import (
    complete_transfer,
    culture_lineage,
    expiring_inputs,
    storage_summary,
)
from creamline.domain_storage_analytics import storage_utilisation_report
from creamline.domain_storage_integrity import storage_integrity_report
from creamline.summaries import pick

storage = area_commands("storage")


_CODE = Arg("code", required=True, help="transfer code")
_VOLUME = Arg("volume-ml", "int", required=True, help="millilitres to move")


def _on(args: dict[str, Value]) -> str:
    return date_value(args).isoformat()


storage.summary("silo levels and utilisation, runs, cultures", storage_summary)

storage.period(
    "culture-propagation",
    "propagation multiplication, generations and dose balance",
    culture_propagation_report,
)

storage.period(
    "input-expiry",
    "culture and rennet receipt, expiry, dose use and wastage",
    input_expiry_report,
)

storage.period(
    "utilisation",
    "silo ledger, pasteurisation margins and culture/rennet expiry risk",
    storage_utilisation_report,
)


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
        **pick(silo, "current_ml", "capacity_ml"),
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


storage.code(
    "culture-lineage",
    "propagation ancestry, generation, and descendants of a culture",
    "culture",
    culture_lineage,
    help="starter culture code",
)


storage.period(
    "storage-integrity",
    "storage integrity: silos, transfers, pasteurisation, cultures, and rennet agreed",
    storage_integrity_report,
)
