"""Environment commands: diversion and effluent summary."""

from __future__ import annotations

from creamline.commands import Arg, Context, read_command, summary_command
from creamline.declarations import Value
from creamline.domain_environment import (
    carbon_intensity,
    effluent_breaches,
    environment_summary,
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
    args=(Arg("sample", positional=True, required=True, help="effluent sample code"),),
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


@read_command(
    "environment",
    "carbon-intensity",
    "period emissions by scope and source, per kg of cheese made",
    args=(Arg("period", positional=True, required=True, help="period as YYYY-MM"),),
)
def carbon(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return carbon_intensity(ctx.store, str(args["period"]))
