"""Compliance commands: summary and expiring certificates."""

from creamline.commands_rows import area_commands
from creamline.domain_compliance import compliance_summary, expiring_certificates

compliance = area_commands("compliance")


compliance.summary(
    "inspections, overdue corrective actions, certificates expiring soon",
    compliance_summary,
    dated=True,
)

compliance.window(
    "expiring",
    "active certificates expiring inside a window",
    "certificates",
    expiring_certificates,
    default_days=60,
)
