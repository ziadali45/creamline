"""Workshop commands: summary and reorder report."""

from creamline.commands import Context, read_command
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_parts_analytics import spare_parts_economics_report
from creamline.domain_workshop import reorder_report, workshop_summary
from creamline.domain_workshop_analytics import maintenance_reliability_report
from creamline.domain_workshop_depth import inspection_due, part_receipts, tool_loans
from creamline.domain_workshop_flow import workshop_flow_report
from creamline.domain_workshop_integrity import workshop_integrity_report

workshop = area_commands("workshop")


workshop.summary("spare parts, overdue work orders, stock value", workshop_summary, dated=True)


@read_command("workshop", "reorder", "active spare parts at or below reorder level")
def reorder(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    rows = reorder_report(ctx.store)
    return {
        "parts": rows,
        "count": len(rows),
        "reorder_cost_cents": sum(
            max(0, int(str(row["shortfall"]))) * int(str(row["unit_cost_cents"])) for row in rows
        ),
    }


workshop.on("inspection-due", "latest verified inspection per equipment", inspection_due)
workshop.on("tool-loans", "tools currently out, overdue named", tool_loans)
workshop.period("part-receipts", "parts received in a period by part", part_receipts)
workshop.period(
    "reliability", "work-order and maintenance reliability", maintenance_reliability_report
)
workshop.period(
    "parts-economics", "spare-parts consumption, cover, dead stock", spare_parts_economics_report
)

workshop.period(
    "workshop-flow",
    "work-order, part, inspection, and loan flow",
    workshop_flow_report,
)

workshop.period(
    "workshop-integrity",
    "equipment, work orders, parts, inspections and tool loans",
    workshop_integrity_report,
)
