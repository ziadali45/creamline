"""Visitor commands: summary, tour sheet, consignment check."""

from __future__ import annotations

from creamline.commands import (
    ON_ARG,
    Arg,
    Context,
    date_value,
    read_command,
    summary_command,
)
from creamline.declarations import Value
from creamline.domain_visitors import (
    consignment_manifest,
    missing_export_documents,
    tours_on,
    visitors_summary,
)

summary_command(
    "visitors",
    "tours today, tasting seats, export consignments and documents",
    visitors_summary,
    dated=True,
)


@read_command(
    "visitors",
    "tour-sheet",
    "tour bookings for one day in start order with revenue",
    args=(ON_ARG,),
)
def tour_sheet(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    rows = tours_on(ctx.store, on)
    return {"on": on.isoformat(), "tours": rows, "count": len(rows)}


@read_command(
    "visitors",
    "consignment-check",
    "export documents still missing verification for one consignment",
    args=(Arg("consignment", positional=True, required=True, help="consignment code"),),
)
def consignment_check(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.get("export_consignment", str(args["consignment"]))
    missing = missing_export_documents(ctx.store, str(record["code"]))
    return {
        "consignment": record["code"],
        "status": record["status"],
        "customs_reference": record["customs_reference"],
        "missing_documents": missing,
        "ready_to_ship": not missing and bool(str(record["customs_reference"] or "").strip()),
    }


@read_command(
    "visitors",
    "manifest",
    "packed lines, weight, and value for one export consignment",
    args=(Arg("consignment", positional=True, required=True, help="consignment code"),),
)
def manifest(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return consignment_manifest(ctx.store, str(args["consignment"]))
