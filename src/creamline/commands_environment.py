"""Environment commands: diversion and effluent summary."""

from __future__ import annotations

from creamline.commands import (
    Context,
    code_arg,
    read_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_effluent_analytics import consent_headroom_report
from creamline.domain_effluent_reports import (
    consent_compliance,
    peak_demand_report,
    utility_bill_report,
    water_balance_report,
)
from creamline.domain_energy_analytics import energy_intensity_report
from creamline.domain_environment import carbon_intensity, effluent_breaches, environment_summary
from creamline.domain_environment_depth import (
    discharge_compliance,
    refrigerant_report,
    spill_register,
    water_usage,
)
from creamline.domain_utility_integrity import utility_integrity_report
from creamline.domain_waste_carbon_analytics import waste_carbon_report
from creamline.domain_water_integrity import water_integrity_report

environment = area_commands("environment")


environment.summary(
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


environment.period(
    "carbon-intensity",
    "period emissions by scope and source, per kg of cheese made",
    carbon_intensity,
)


environment.period("refrigerant", "net refrigerant added and CO2e by gas", refrigerant_report)
environment.period("water-usage", "water usage per meter against milk intake", water_usage)
environment.period(
    "water-integrity",
    "meter cadence, estimated share, staleness, balance reconciliation",
    water_integrity_report,
)
environment.period("discharge", "effluent loads and consent breaches", discharge_compliance)
environment.on("spills", "open chemical spills and notification state", spill_register)

environment.period(
    "consent-compliance", "results against discharge consent limits", consent_compliance
)
environment.period(
    "water-balance-trend", "intake shares and unaccounted trend", water_balance_report
)
environment.period("utility-bills", "billed against contract-expected cost", utility_bill_report)
environment.period("peak-demand", "peak demand by utility", peak_demand_report)

environment.period(
    "consent-headroom",
    "consent headroom trend coverage discharge volume and load",
    consent_headroom_report,
)
environment.period(
    "energy-intensity",
    "utility intensity per milk and cheese boiler and water variance",
    energy_intensity_report,
)

environment.period(
    "waste-carbon",
    "waste diversion and cost per kg, carbon concentration, spill notification",
    waste_carbon_report,
)
environment.period(
    "utility-integrity",
    "readings, contracts, bills, peaks, refrigerant, and spills agreed",
    utility_integrity_report,
)
