"""Workforce commands: summary and training expiry report."""

from creamline.commands import summary_command, window_command
from creamline.domain_workforce import training_expiring, workforce_summary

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
