"""Compliance commands: summary and expiring certificates."""

from creamline.commands_rows import area_commands
from creamline.domain_compliance import compliance_summary, expiring_certificates
from creamline.domain_compliance_analytics import compliance_analytics_report
from creamline.domain_compliance_integrity import compliance_integrity_report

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

compliance.period(
    "assurance-analytics",
    "inspection outcomes, action closure and backlog, certificate cover",
    compliance_analytics_report,
)


compliance.period(
    "compliance-integrity",
    "compliance integrity: inspections, corrective actions, and certificates agreed",
    compliance_integrity_report,
)
