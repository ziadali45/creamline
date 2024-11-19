"""Compliance commands: summary and expiring certificates."""

from creamline.commands_rows import summary_command, window_command
from creamline.domain_compliance import compliance_summary, expiring_certificates

summary_command(
    "compliance",
    "inspections, overdue corrective actions, certificates expiring soon",
    compliance_summary,
    dated=True,
)

window_command(
    "compliance",
    "expiring",
    "active certificates expiring inside a window",
    "certificates",
    expiring_certificates,
    default_days=60,
)
