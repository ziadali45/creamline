"""Visitor commands: summary, tour sheet, consignment check."""

from __future__ import annotations

from creamline.commands import (
    ON_ARG,
    Context,
    code_arg,
    date_value,
    read_command,
)
from creamline.commands_rows import code_command, on_command, period_command, summary_command
from creamline.declarations import Value
from creamline.domain_visitors import (
    consignment_manifest,
    missing_export_documents,
    tours_on,
    visitors_summary,
)
from creamline.domain_visitors_depth import (
    customs_register,
    events_report,
    feedback_report,
    freight_report,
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
    args=(code_arg("consignment"),),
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


code_command(
    "visitors",
    "manifest",
    "packed lines, weight, and value for one export consignment",
    "consignment",
    consignment_manifest,
)


period_command("visitors", "events", "private-event revenue, deposits, venue use", events_report)
period_command(
    "visitors", "feedback", "visitor ratings by source, low ratings named", feedback_report
)
period_command(
    "visitors", "freight", "freight spend and cost per manifest kilogram", freight_report
)
on_command("visitors", "customs", "customs declarations and duty variance", customs_register)
