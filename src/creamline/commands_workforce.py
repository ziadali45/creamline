"""Workforce commands: summary, training expiry, training matrix."""

from datetime import date

from creamline.commands import (
    Context,
    read_command,
    summary_command,
    window_command,
)
from creamline.declarations import Value
from creamline.domain_workforce import (
    training_expiring,
    training_matrix,
    workforce_summary,
)

summary_command(
    "workforce",
    "staff, who is away today, training expiring soon",
    workforce_summary,
    dated=True,
)

window_command(
    "workforce",
    "training-expiring",
    "training records expiring inside a window",
    "training",
    training_expiring,
    default_days=60,
)


@read_command(
    "workforce",
    "training-matrix",
    "per-person held, expired, and missing required courses",
)
def matrix(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return training_matrix(ctx.store, date.today())
