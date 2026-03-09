"""Grading-panel period analytics: completeness, agreement, leniency.

Expected score cells are declared members times wheels scored, so a
short panel cannot hide behind its own average. Cancelled panels and
void scores are counted beside, never in the figures.
"""

from __future__ import annotations

from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    aged_codes,
    cells_of,
    codes_where,
    count_where,
    distribution,
    grouped_by,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    share_of,
    sorted_codes,
    sorted_counts,
    top_of,
)
from creamline.units import (
    WEEKDAYS,
    date_of,
    delta_or_none,
    int_field,
    per_of,
    period_bounds,
    previous_period,
)

_ASPECTS = ("appearance", "texture", "flavour")
_PANEL_BASIS = {"panels": "dated panel_on in period; cancelled beside, scheduled+held figured",
          "scores": "recorded on those panels; void and cancelled-panel scores beside",
          "completeness": "expected cells = member_count x wheels scored at the panel",
          "mean_tenths": "aspect total x10 over 3x scores, floored; deviation vs cohort",
          "disagreement": "per panel+wheel spread of scorer aspect totals (0-300)",
          "gaps": "duration, blind tasting, qualification, comments, temperature None",
          }  # fmt: skip
_PANEL_GAPS = dict.fromkeys(("duration_minutes", "blind_tasting", "scorer_qualification",
                       "comments", "serving_temperature_mdeg"))  # fmt: skip


def _total(row: Record) -> int:
    return sum(int_field(row, f"{aspect}_score") for aspect in _ASPECTS)


def _mean_tenths(rows: list[Record]) -> int | None:
    return per_of(sum(_total(row) for row in rows), 3 * len(rows), 10)


def _distinct(rows: list[Record], field: str) -> set[str]:
    return {str(row[field]) for row in rows}


def _chair_cell(rows: list[Record], by_panel: dict[str, list[Record]]) -> dict[str, object]:
    own = [row for panel in rows for row in by_panel.get(str(panel["code"]), [])]
    return {"panels": len(rows), "held": count_where(rows, "status", "held"),
            "scheduled": count_where(rows, "status", "scheduled"),
            "member_places": sum(int_field(r, "member_count") for r in rows),
            "scores": len(own), "wheels": len(_distinct(own, "wheel")),
            "mean_score_tenths": _mean_tenths(own)}  # fmt: skip


def _completeness(live: list[Record], by_panel: dict[str, list[Record]]) -> dict[str, object]:
    expected = recorded = 0
    short: list[dict[str, object]] = []
    excess: list[dict[str, object]] = []
    partial: list[str] = []
    full: list[str] = []
    for panel in live:
        rows = by_panel.get(str(panel["code"]), [])
        members, scorers = int_field(panel, "member_count"), _distinct(rows, "scorer")
        wheels, code = _distinct(rows, "wheel"), str(panel["code"])
        expected += members * len(wheels)
        recorded += len(rows)
        entry = {"panel": code, "declared": members, "scorers": len(scorers)}
        if len(scorers) < members:
            short.append(entry)
        if len(scorers) > members:
            excess.append(entry)
        if rows and len(rows) < len(scorers) * len(wheels):
            partial.append(code)
        if rows and len(scorers) == members and len(rows) == members * len(wheels):
            full.append(code)
    return {"expected_cells": expected, "recorded_cells": recorded,
            "shortfall_cells": expected - recorded,
            "completeness_bp": ratio_bp_or_none(recorded, expected),
            "panels_full": sorted(full),
            "panels_short_scorers": sorted(short, key=lambda r: str(r["panel"])),
            "panels_excess_scorers": sorted(excess, key=lambda r: str(r["panel"])),
            "panels_partial_wheels": sorted(partial),
            "wheels_per_panel": distribution(
                len(_distinct(by_panel.get(str(p["code"]), []), "wheel")) for p in live),
            "scorers_per_panel": distribution(
                len(_distinct(by_panel.get(str(p["code"]), []), "scorer")) for p in live),
            }  # fmt: skip


def _score_figures(
    scores: list[Record], void: int, on_cancelled: int, orphans: list[str]
) -> dict[str, object]:
    aspects: dict[str, dict[str, object]] = {}
    for aspect in _ASPECTS:
        values = [int_field(row, f"{aspect}_score") for row in scores]
        aspects[aspect] = {"marks": distribution(values),
                           "mean_tenths": per_of(sum(values), len(values), 10),
                           "below_50": sum(1 for v in values if v < 50),
                           "perfect_100": sum(1 for v in values if v == 100)}  # fmt: skip
    ranked = sorted(_ASPECTS, key=lambda a: (int(str(aspects[a]["mean_tenths"] or -1)),
                                             _ASPECTS.index(a)))  # fmt: skip
    groups = grouped_by(scores, lambda row: f"{row['panel']}\x00{row['wheel']}")
    spreads: list[int] = []
    widest: dict[str, object] | None = None
    for key in sorted(groups):
        totals = [_total(row) for row in groups[key]]
        if len(totals) < 2:
            continue
        spread = max(totals) - min(totals)
        spreads.append(spread)
        if widest is None or spread > int(str(widest["spread"])):
            panel, wheel = key.split("\x00")
            widest = {"panel": panel, "wheel": wheel, "spread": spread,
                      "scorers": len(totals)}  # fmt: skip
    return {"recorded": len(scores), "void_scores": void,
            "scores_on_cancelled": on_cancelled, "orphan_scores": orphans,
            "overall_mean_tenths": _mean_tenths(scores),
            "score_total": distribution(_total(row) for row in scores),
            "aspects": aspects,
            "weakest_aspect": ranked[0] if scores else None,
            "strongest_aspect": ranked[-1] if scores else None,
            "perfect_scores": sorted_codes(
                scores, lambda r: all(int_field(r, f"{a}_score") == 100 for a in _ASPECTS)),
            "zero_aspect_scores": sorted_codes(
                scores, lambda r: any(int_field(r, f"{a}_score") == 0 for a in _ASPECTS)),
            "panel_wheel_groups": len(groups),
            "single_scorer_groups": sum(1 for rows in groups.values() if len(rows) == 1),
            "spread": distribution(spreads), "widest_disagreement": widest}  # fmt: skip


def _scorer_figures(
    live: list[Record], scores: list[Record], by_panel: dict[str, list[Record]], overall: int | None
) -> dict[str, object]:
    by_scorer = grouped_by(scores, "scorer")

    def cell(rows: list[Record]) -> dict[str, object]:
        mean = _mean_tenths(rows)
        return {"scores": len(rows), "panels": len(_distinct(rows, "panel")),
                "wheels": len(_distinct(rows, "wheel")), "mean_score_tenths": mean,
                "deviation_tenths": mean - overall
                if mean is not None and overall is not None else None,
                "share_bp": share_of(rows, scores)}  # fmt: skip

    own = [
        {"panel": str(p["code"]), "chair": str(p["chair"])}
        for p in live
        if str(p["chair"]) in _distinct(by_panel.get(str(p["code"]), []), "scorer")
    ]
    return {"scorers": len(by_scorer), "cells": cells_of(by_scorer, cell),
            "repeat_scorers": sorted(name for name, rows in by_scorer.items()
                                     if len(_distinct(rows, "panel")) >= 2),
            "top_scorer": top_of({n: len(r) for n, r in by_scorer.items()},
                                 len(scores), "scores"),
            "chair_scored_own_panel": sorted(own, key=lambda r: str(r["panel"])),
            "chairs_who_scored": len(_distinct(live, "chair") & set(by_scorer))}  # fmt: skip


def _wheel_figures(store: Store, live: list[Record], scores: list[Record]) -> dict[str, object]:
    wheels, panels = records_by_code(store, "cheese_wheel"), {str(row["code"]): row for row in live}
    by_wheel = grouped_by(scores, "wheel")
    ages: list[int] = []
    under: list[dict[str, object]] = []
    seen: set[tuple[str, str]] = set()
    for row in scores:
        pair = (str(row["panel"]), str(row["wheel"]))
        wheel, panel = wheels.get(pair[1]), panels.get(pair[0])
        if pair in seen or wheel is None or panel is None:
            continue
        seen.add(pair)
        made, sat = date_of(wheel.get("made_on")), date_of(panel.get("panel_on"))
        if made is None or sat is None:
            continue
        ages.append((sat - made).days)
        if ages[-1] < int_field(wheel, "min_age_days"):
            under.append({"panel": pair[0], "wheel": pair[1], "age_days": ages[-1],
                          "min_age_days": int_field(wheel, "min_age_days")})  # fmt: skip
    scored = [wheels[code] for code in by_wheel if code in wheels]
    styles = grouped_by(
        scores,
        lambda row: (
            str(wheels[str(row["wheel"])].get("style") or "unstated")
            if str(row["wheel"]) in wheels
            else "unregistered"
        ),
    )

    def cell(rows: list[Record]) -> dict[str, object]:
        return {"panels": len(_distinct(rows, "panel")), "scores": len(rows),
                "mean_score_tenths": _mean_tenths(rows)}  # fmt: skip

    return {"wheels_scored": len(by_wheel), "cells": cells_of(by_wheel, cell),
            "repeat_wheels": sorted(code for code, rows in by_wheel.items()
                                    if len(_distinct(rows, "panel")) >= 2),
            "unregistered_wheels": sorted(c for c in by_wheel if c not in wheels),
            "by_wheel_status": sorted_counts(scored, "status"),
            "terminal_wheels_scored": sorted(str(r["code"]) for r in scored
                                             if r["status"] in ("sold", "cut", "discarded")),
            "age_at_panel_days": distribution(ages),
            "under_min_age": sorted(under, key=lambda r: (str(r["panel"]), str(r["wheel"]))),
            "by_style": cells_of(styles, lambda rows: {
                "wheels": len(_distinct(rows, "wheel")), "scores": len(rows),
                "mean_score_tenths": _mean_tenths(rows)})}  # fmt: skip


def panel_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Panel cohort for a period: staffing, agreement, leniency, cover."""
    dated = period_rows(store, "grading_panel", "panel_on", period)
    live = [row for row in dated if row["status"] != "cancelled"]
    cancelled = [row for row in dated if row["status"] == "cancelled"]
    live_codes, cancelled_codes = _distinct(live, "code"), _distinct(cancelled, "code")
    every_panel, all_scores = (
        records_by_code(store, "grading_panel"),
        store.all_records("panel_score"),
    )
    scores = [
        row for row in all_scores if row["status"] == "recorded" and str(row["panel"]) in live_codes
    ]
    by_panel = grouped_by(scores, "panel")
    days = sorted({str(row["panel_on"]) for row in live})
    gaps = [(date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in pairwise(days)]
    held = count_where(live, "status", "held")
    held_bp = ratio_bp_or_none(held, len(live))
    prior = [
        row
        for row in period_rows(store, "grading_panel", "panel_on", previous_period(period))
        if row["status"] != "cancelled"
    ]
    prior_scores = [
        row
        for row in all_scores
        if row["status"] == "recorded" and str(row["panel"]) in _distinct(prior, "code")
    ]
    prior_held = ratio_bp_or_none(count_where(prior, "status", "held"), len(prior))
    overall, prior_mean = _mean_tenths(scores), _mean_tenths(prior_scores)
    recorded_panels = {str(r["panel"]) for r in all_scores if r["status"] == "recorded"}
    panels = {"count": len(live), "cancelled": len(cancelled),
              "by_status": sorted_counts(live, "status"), "held_bp": held_bp,
              "chairs": len(_distinct(live, "chair")),
              "chair_cells": cells_of(grouped_by(live, "chair"),
                                      lambda rows: _chair_cell(rows, by_panel)),
              "member_count": distribution(int_field(r, "member_count") for r in live),
              "declared_member_places": sum(int_field(r, "member_count") for r in live),
              "by_weekday": sorted_counts(live, lambda r: WEEKDAYS[day.weekday()]
                                          if (day := date_of(r["panel_on"])) else ""),
              "active_days": len(days), "day_gaps": distribution(gaps),
              "scheduled_still_open": aged_codes(
                  [r for r in live if r["status"] == "scheduled"], "panel_on",
                  period_bounds(period)[1], "days_since_panel"),
              "held_without_scores": codes_where(
                  [r for r in live if r["status"] == "held"],
                  lambda r: str(r["code"]) not in by_panel),
              "cancelled_with_scores": sorted(cancelled_codes & recorded_panels),
              }  # fmt: skip
    previous = {"panels": len(prior), "held_bp": prior_held,
                "held_bp_delta_bp": delta_or_none(held_bp, prior_held),
                "scores": len(prior_scores),
                "scores_delta_bp": delta_or_none(len(scores), len(prior_scores)),
                "mean_score_tenths": prior_mean,
                "mean_tenths_delta_bp": delta_or_none(overall, prior_mean)}  # fmt: skip
    panel_sections: dict[str, object] = {
        "panels": panels,
        "scores": _score_figures(
            scores,
            sum(1 for r in all_scores if r["status"] == "void" and str(r["panel"]) in live_codes),
            sum(
                1
                for r in all_scores
                if r["status"] == "recorded" and str(r["panel"]) in cancelled_codes
            ),
            sorted_codes(all_scores, lambda r: str(r["panel"]) not in every_panel),
        ),
        "completeness": _completeness(live, by_panel),
        "scorers": _scorer_figures(live, scores, by_panel, overall),
        "wheels": _wheel_figures(store, live, scores),
        "previous": previous,
    }
    return analytics_report(period, dict(_PANEL_BASIS), panel_sections, gaps=dict(_PANEL_GAPS))
