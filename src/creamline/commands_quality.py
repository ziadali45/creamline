"""Quality commands: summary, medal table, attribute averages."""

from creamline.commands import Context, read_command
from creamline.commands_rows import on_command, period_command, summary_command
from creamline.declarations import Value
from creamline.domain_quality import attribute_averages, medal_table, quality_summary
from creamline.domain_quality_depth import (
    complaints_report,
    composition_report,
    retained_samples,
    shelf_life_report,
)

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


period_command(
    "quality", "complaints", "complaints by category and severity, ageing", complaints_report
)
on_command(
    "quality", "retained-samples", "stored retained samples, disposal overdue", retained_samples
)
on_command("quality", "shelf-life", "running shelf-life trials and proven lives", shelf_life_report)
period_command("quality", "composition", "composition pass rate by test type", composition_report)
