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
from creamline.summaries import by_status

if TYPE_CHECKING:
    from creamline.store import Store

ATTRIBUTES = ("appearance", "aroma", "flavour", "texture", "overall")


def _entry_validate(store: Store, values: Record, existing: Record | None) -> None:
    rows = store.conn.execute(
        "SELECT code FROM competition_entries "
        "WHERE wheel = ? AND competition = ? AND status != 'withdrawn'",
        (values.get("wheel"), values.get("competition")),
    ).fetchall()
    for (code,) in rows:
        if existing is None or code != existing["code"]:
            raise conflict(
                "wheel_already_entered",
                f"wheel {values.get('wheel')!r} already entered in "
                f"{values.get('competition')!r} as {code!r}",
            )


def _score_validate(store: Store, values: Record, existing: Record | None) -> None:
    panel = store.find("sensory_panel", str(values.get("panel")))
    if panel is not None and panel["status"] == "cancelled":
        raise conflict("panel_cancelled", f"sensory panel {panel['code']!r} was cancelled")
    rows = store.conn.execute(
        "SELECT code FROM sensory_scores WHERE panel = ? AND panellist = ? "
        "AND attribute = ? AND status = 'recorded'",
        (values.get("panel"), values.get("panellist"), values.get("attribute")),
    ).fetchall()
    for (code,) in rows:
        if existing is None or code != existing["code"]:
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
    return {
        **by_status(
            store,
            entries="competition_entry",
            panels="sensory_panel",
            scores="sensory_score",
        ),
        "medals": medal_table(store),
        "attribute_averages": attribute_averages(store),
    }


register("competition_entry", Hooks(validate=_entry_validate))
register("sensory_score", Hooks(validate=_score_validate))
