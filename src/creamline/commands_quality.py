"""Quality commands: summary, medal table, attribute averages."""

from creamline.commands import Context, read_command
from creamline.commands_rows import summary_command
from creamline.declarations import Value
from creamline.domain_quality import attribute_averages, medal_table, quality_summary

summary_command(
    "quality",
    "competition entries and medals, sensory attribute averages",
    quality_summary,
    dated=True,
)


@read_command("quality", "medals", "judged competition medals by tier")
def medals(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    table = medal_table(ctx.store)
    return {"medals": table, "judged": sum(table.values())}


@read_command(
    "quality", "attribute-averages", "mean sensory score per attribute over held panels, in tenths"
)
def averages(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    result = attribute_averages(ctx.store)
    return {"attributes": result, "count": len(result)}
