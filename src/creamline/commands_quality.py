"""Quality commands: summary, medals, averages, lab and outcome analytics."""

from creamline.commands import Context, read_command
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_lab_analytics import lab_nonconformance_report
from creamline.domain_lab_integrity import lab_integrity_report
from creamline.domain_quality import attribute_averages, medal_table, quality_summary
from creamline.domain_quality_analytics import quality_outcomes_report
from creamline.domain_quality_depth import (
    complaints_report,
    composition_report,
    retained_samples,
    shelf_life_report,
)
from creamline.domain_quality_lab import lab_quality_report, label_proof_report

quality = area_commands("quality")


quality.summary(
    "competition entries and medals, sensory attribute averages", quality_summary, dated=True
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


quality.period("complaints", "complaints by category and severity, ageing", complaints_report)
quality.on("retained-samples", "stored retained samples, disposal overdue", retained_samples)
quality.on("shelf-life", "running shelf-life trials and proven lives", shelf_life_report)
quality.period("composition", "composition pass rate by test type", composition_report)


quality.period("lab", "proficiency, instrument drift, swabs, micro", lab_quality_report)
quality.on("label-proofs", "approved label version per product", label_proof_report)

quality.period(
    "lab-nonconformance", "lab margins, repeats, drift and bias", lab_nonconformance_report
)
quality.period(
    "outcomes", "complaint, custody, proof, panel and medal cohorts", quality_outcomes_report
)
quality.period(
    "lab-integrity",
    "samples, bench, instruments, calibration and retained agreement",
    lab_integrity_report,
)
