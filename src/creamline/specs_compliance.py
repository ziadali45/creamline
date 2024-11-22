"""Compliance declarations: inspections, actions, certificates."""

from creamline.declarations import choice, date_field, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("compliance", "regulatory inspections, corrective actions, certificates")

INSPECTION = area.declare(
    "inspection",
    text("inspector", required=True),
    text("authority"),
    date_field("inspected_on", required=True),
    text("scope", required=True),
    choice("result", "pass", "conditional", "fail", required=True),
    date_field("next_due_on"),
    flow="recorded>closed|void",
    summary="One regulatory or customer inspection. A fail or "
    "conditional result cannot close while its corrective actions "
    "remain open.",
)

COMPLIANCE_ACTION = area.declare(
    "compliance_action",
    ref("inspection", "inspection", required=True),
    text("description", required=True, help="description of this compliance action"),
    date_field("due_on", required=True, help="date this compliance action was due"),
    date_field("done_on", help="done on of this compliance action"),
    text("owner"),
    flow="open>done|waived",
    summary="One corrective action from an inspection, with an "
    "owner and a due date. Overdue open actions block closure.",
)

CERTIFICATE = area.declare(
    "certificate",
    choice(
        "kind", "food_safety", "organic", "export_health", "animal_welfare", "other", required=True
    ),
    text("issuer", required=True),
    text("reference"),
    date_field("issued_on", required=True, help="date this certificate was issued"),
    date_field("expires_on", required=True, help="expires on of this certificate"),
    flow="active>suspended|expired; suspended>active|expired",
    summary="One held certificate. Expiry must follow issue; "
    "summaries surface certificates expiring inside a window so "
    "renewal is scheduled, not discovered.",
)
