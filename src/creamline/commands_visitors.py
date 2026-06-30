"""Visitor commands: summary, tour sheet, consignment check."""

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
from creamline.domain_export_analytics import export_lane_report
from creamline.domain_export_integrity import export_integrity_report
from creamline.domain_export_pack_reports import (
    export_readiness,
    pack_manifest,
    pack_register,
)
from creamline.domain_visitor_analytics import visitor_funnel_report
from creamline.domain_visitor_flow import visitor_flow_report
from creamline.domain_visitor_ops import (
    guide_roster_report,
    incident_register,
    season_pass_report,
)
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
from creamline.summaries import pick

visitors = area_commands("visitors")


visitors.summary(
    "tours today, tasting seats, export consignments and documents", visitors_summary, dated=True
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
        **pick(record, "status", "customs_reference"),
        "missing_documents": missing,
        "ready_to_ship": not missing and bool(str(record["customs_reference"] or "").strip()),
    }


visitors.code(
    "manifest",
    "packed lines, weight, and value for one export consignment",
    "consignment",
    consignment_manifest,
)


visitors.period("events", "private-event revenue, deposits, venue use", events_report)
visitors.period("feedback", "visitor ratings by source, low ratings named", feedback_report)
visitors.period("freight", "freight spend and cost per manifest kilogram", freight_report)
visitors.on("customs", "customs declarations and duty variance", customs_register)

visitors.code(
    "pack-manifest",
    "packs, line weight vs net, and pallet loads for one consignment",
    "consignment",
    pack_manifest,
)
visitors.dated("export-readiness", "ship blockers per prepared consignment", export_readiness)
visitors.period("pack-register", "packs closed, inspections, indicators", pack_register)

visitors.period("guide-roster", "guide tours, visitors, and cost", guide_roster_report)
visitors.period("incidents", "visitor incidents, open ones named", incident_register)
visitors.on("season-passes", "active passes, allowance left, expiry", season_pass_report)
visitors.period(
    "export-lanes", "export lanes: freight, lead, documents, quality", export_lane_report
)
visitors.period(
    "visitor-funnel", "visitor funnel, revenue, guides, pass breakage", visitor_funnel_report
)

visitors.period(
    "visitor-flow",
    "tour, tasting, pass, event, and feedback flow",
    visitor_flow_report,
)

visitors.period(
    "export-integrity",
    "consignments, documents, packs, freight and customs agreement",
    export_integrity_report,
)
