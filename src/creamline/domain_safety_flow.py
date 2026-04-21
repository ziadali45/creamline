"""Safety flow: actions, hygiene, recalls, drills, checks.

Safety reports state corrective registers, hygiene,
deviation closure, and HACCP monitoring as separate
registers. This report states the safety cycle as it
moved in a period: corrective actions opened, ATP
swabs and changeovers, pest visits, recall cases and
drills, and HACCP checks due, each dated by its own
recorded date. No action verified date is recorded:
verification lag is ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_safety_flow_sections import (
    action_cells,
    hygiene_cells,
    recall_cells,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import period_bounds, previous_period

_SAFETY_FLOW_BASIS = {
    "actions": "opened in the period; lead days completed less opened, overdue open at period end",
    "hygiene": "swabbed, cleaned, and visited in the period; pass and station cover as recorded",
    "recalls_checks": "recalls opened, drills started, and checks due in the period",
    "previous": "the same opened, swabbed, and due derivations over the previous period",
}

_SAFETY_FLOW_GAPS = {
    "action_verified_on": None,
    "swab_reswab_link": None,
    "recall_closed_on": None,
}


def _safety_headline(actions: list[Record], swabs: list[Record], period: str) -> dict[str, object]:
    """Opened and swabbed totals for one period."""
    return {
        "actions_opened": len(in_period(actions, "opened_on", period)),
        "swabs": len(in_period(swabs, "swabbed_on", period)),
        "swabs_failed": sum(
            1 for row in in_period(swabs, "swabbed_on", period) if not row["passed"]
        ),
    }


def safety_flow_report(store: Store, period: str) -> dict[str, object]:
    """Corrective, hygiene, recall, drill, and check flow."""
    _start, end = period_bounds(period)
    actions = store.all_records("corrective_action")
    swabs = store.all_records("atp_swab")
    changeovers = store.all_records("allergen_changeover")
    pest_visits = store.all_records("pest_control_visit")
    recalls = store.all_records("recall_case")
    drills = store.all_records("recall_drill")
    checks = store.all_records("haccp_check")
    action_section = action_cells(in_period(actions, "opened_on", period), end)
    hygiene_section = hygiene_cells(
        in_period(swabs, "swabbed_on", period),
        in_period(changeovers, "cleaned_on", period),
        in_period(pest_visits, "visited_on", period),
    )
    headline = _safety_headline(actions, swabs, period)
    previous = _safety_headline(actions, swabs, previous_period(period))
    safety_sections: dict[str, object] = {
        "actions": action_section,
        "hygiene": hygiene_section,
        "recalls_checks": recall_cells(
            in_period(recalls, "opened_on", period),
            in_period(drills, "started_on", period),
            in_period(checks, "due_on", period),
        ),
        "cycle": {
            "actions_opened": action_section["actions"],
            "actions_completed": action_section["completed"],
            "swabs_failed": hygiene_section["failed"],
            "pest_findings": hygiene_section["findings"],
        },
        "previous": {
            "period": previous_period(period),
            **previous,
            "opened_delta": int(str(headline["actions_opened"]))
            - int(str(previous["actions_opened"])),
        },
    }
    return analytics_report(
        period, _SAFETY_FLOW_BASIS, safety_sections, gaps=dict(_SAFETY_FLOW_GAPS)
    )
