"""Environment commands: diversion and effluent summary."""

from __future__ import annotations

from datetime import date

from creamline.commands import Arg, Context, read_command
from creamline.declarations import Value
from creamline.domain_environment import effluent_breaches, environment_summary


@read_command(
    "environment",
    "summary",
    "waste by destination, diversion rate, disposal cost, effluent breaches",
)
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return environment_summary(ctx.store, date.today())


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
