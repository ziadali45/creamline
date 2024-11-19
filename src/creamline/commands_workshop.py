"""Workshop commands: summary and reorder report."""

from creamline.commands import Context, read_command
from creamline.commands_rows import summary_command
from creamline.declarations import Value
from creamline.domain_workshop import reorder_report, workshop_summary

summary_command(
    "workshop", "spare parts, overdue work orders, stock value", workshop_summary, dated=True
)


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
