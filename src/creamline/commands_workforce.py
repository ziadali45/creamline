"""Workforce commands: summary, training expiry, training matrix."""

from creamline.commands_rows import (
    dated_command,
    summary_command,
    window_command,
)
from creamline.domain_workforce import (
    training_expiring,
    training_matrix,
    workforce_summary,
)

summary_command(
    "workforce", "staff, who is away today, training expiring soon", workforce_summary, dated=True
)

window_command(
    "workforce",
    "training-expiring",
    "training records expiring inside a window",
    "training",
    training_expiring,
    default_days=60,
)


dated_command(
    "workforce",
    "training-matrix",
    "per-person held, expired, and missing required courses",
    training_matrix,
)
