"""Quality domain rules: competition entries and sensory scores.

One live entry per wheel per competition; judging must record a
medal outcome. One score per panellist per attribute per panel.
Attribute averages use exact integer arithmetic over held panels.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary

if TYPE_CHECKING:
    from creamline.store import Store

ATTRIBUTES = ("appearance", "aroma", "flavour", "texture", "overall")


def _entry_validate(store: Store, values: Record, existing: Record | None) -> None:
    code = store.conflicting_code(
        "competition_entry",
        {"wheel": values.get("wheel"), "competition": values.get("competition")},
        exclude_statuses=("withdrawn",),
        existing_code=str(existing["code"]) if existing else None,
    )
    if code is not None:
        raise conflict(
            "wheel_already_entered",
            f"wheel {values.get('wheel')!r} already entered in "
            f"{values.get('competition')!r} as {code!r}",
        )


def _score_validate(store: Store, values: Record, existing: Record | None) -> None:
    panel = store.find("sensory_panel", str(values.get("panel")))
    if panel is not None and panel["status"] == "cancelled":
        raise conflict("panel_cancelled", f"sensory panel {panel['code']!r} was cancelled")
    code = store.conflicting_code(
        "sensory_score",
        {
            "panel": values.get("panel"),
            "panellist": values.get("panellist"),
            "attribute": values.get("attribute"),
            "status": "recorded",
        },
        existing_code=str(existing["code"]) if existing else None,
    )
    if code is not None:
        raise conflict(
            "score_already_recorded",
            f"{values.get('panellist')!r} already scored "
            f"{values.get('attribute')} on panel {values.get('panel')!r}",
        )


def attribute_averages(store: Store) -> dict[str, dict[str, object]]:
    """Mean score per attribute over held panels, exact to tenths."""
    held = {
        str(row["code"]) for row in store.all_records("sensory_panel", filters={"status": "held"})
    }
    totals: dict[str, list[int]] = {name: [] for name in ATTRIBUTES}
    for row in store.all_records("sensory_score", filters={"status": "recorded"}):
        if str(row["panel"]) in held:
            totals[str(row["attribute"])].append(int(row["score"] or 0))
    result: dict[str, dict[str, object]] = {}
    for name, scores in totals.items():
        if scores:
            result[name] = {
                "scores": len(scores),
                "average_tenths": sum(scores) * 10 // len(scores),
            }
    return result


def medal_table(store: Store) -> dict[str, int]:
    table = {"gold": 0, "silver": 0, "bronze": 0, "none": 0}
    for row in store.all_records("competition_entry", filters={"status": "judged"}):
        table[str(row["medal"] or "none")] += 1
    return table


def quality_summary(store: Store, today: date) -> dict[str, object]:
    return merged_summary(
        store,
        {
            "medals": medal_table(store),
            "attribute_averages": attribute_averages(store),
        },
        entries="competition_entry",
        panels="sensory_panel",
        scores="sensory_score",
    )


register("competition_entry", Hooks(validate=_entry_validate))
register("sensory_score", Hooks(validate=_score_validate))
