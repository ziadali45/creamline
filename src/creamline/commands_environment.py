"""Environment commands: diversion and effluent summary."""

from __future__ import annotations

from creamline.commands import (
    Context,
    code_arg,
    read_command,
)
from creamline.commands_rows import on_command, period_command, summary_command
from creamline.declarations import Value
from creamline.domain_environment import carbon_intensity, effluent_breaches, environment_summary
from creamline.domain_environment_depth import (
    discharge_compliance,
    refrigerant_report,
    spill_register,
    water_usage,
)

summary_command(
    "environment",
    "waste by destination, diversion rate, disposal cost, effluent breaches",
    environment_summary,
    dated=True,
)


@read_command(
    "environment",
    "effluent-check",
    "consent bands one effluent sample breaches, named",
    args=(code_arg("sample", "effluent sample code"),),
)
def effluent_check(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    record = ctx.store.get("effluent_sample", str(args["sample"]))
    breaches = effluent_breaches(record)
    return {
        "sample": record["code"],
        "sampled_on": record["sampled_on"],
        "compliant": not breaches,
        "breaches": breaches,
    }


period_command(
    "environment",
    "carbon-intensity",
    "period emissions by scope and source, per kg of cheese made",
    carbon_intensity,
)


period_command(
    "environment", "refrigerant", "net refrigerant added and CO2e by gas", refrigerant_report
)
period_command(
    "environment", "water-usage", "water usage per meter against milk intake", water_usage
)
period_command(
    "environment", "discharge", "effluent loads and consent breaches", discharge_compliance
)
on_command("environment", "spills", "open chemical spills and notification state", spill_register)
