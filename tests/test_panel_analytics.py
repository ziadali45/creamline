"""Panel period analytics: completeness, agreement, leniency exact."""

from __future__ import annotations

from conftest import Cli, SeedStore, make, refuses
from test_affinage_panels import seed_panel, seed_score
from test_aging import seed_wheel

from creamline.domain_panel_analytics import panel_analytics_report

# code, made_on, min_age_days, style, final status
_WHEELS = [
    ("wheel-1", "2026-06-03", 60, "cheddar", "aging"),
    ("wheel-2", "2026-08-20", 60, "brie", "aging"),
    ("wheel-3", "2026-05-01", 30, "cheddar", "sold"),
    ("wheel-4", "2026-07-01", 60, "", "aging"),
]  # fmt: skip
# code, panel_on, chair, member_count, final status
_PANELS = [
    ("panel-aug", "2026-08-15", "quinn", 2, "held"),
    ("panel-1", "2026-09-05", "quinn", 3, "held"),
    ("panel-2", "2026-09-12", "mia", 2, "held"),
    ("panel-3", "2026-09-13", "quinn", 2, "scheduled"),
    ("panel-4", "2026-09-20", "leo", 2, "cancelled"),
    ("panel-5", "2026-09-26", "mia", 4, "scheduled"),
    ("panel-6", "2026-09-18", "leo", 2, "held"),
    ("panel-7", "2026-09-19", "leo", 2, "held"),
]  # fmt: skip
# code, panel, wheel, scorer, appearance, texture, flavour, final status
_SCORES = [
    ("s-a1", "panel-aug", "wheel-1", "quinn", 80, 80, 80, "recorded"),
    ("s-a2", "panel-aug", "wheel-1", "mia", 70, 70, 70, "recorded"),
    ("s1", "panel-1", "wheel-1", "quinn", 90, 88, 92, "recorded"),
    ("s2", "panel-1", "wheel-1", "mia", 84, 80, 86, "recorded"),
    ("s3", "panel-1", "wheel-1", "leo", 60, 50, 40, "recorded"),
    ("s4", "panel-1", "wheel-2", "quinn", 100, 100, 100, "recorded"),
    ("s5", "panel-1", "wheel-2", "mia", 0, 50, 50, "recorded"),
    ("s6", "panel-2", "wheel-1", "mia", 88, 86, 84, "recorded"),
    ("s7", "panel-2", "wheel-1", "quinn", 92, 90, 88, "recorded"),
    ("s8", "panel-2", "wheel-3", "mia", 70, 72, 74, "recorded"),
    ("s9", "panel-2", "wheel-3", "quinn", 68, 70, 72, "recorded"),
    ("s10", "panel-3", "wheel-4", "quinn", 55, 65, 75, "recorded"),
    ("s11", "panel-4", "wheel-1", "leo", 10, 10, 10, "recorded"),
    ("s12", "panel-6", "wheel-4", "leo", 80, 80, 80, "void"),
    ("s13", "panel-6", "wheel-4", "mia", 82, 82, 82, "void"),
    ("s14", "panel-7", "wheel-4", "leo", 75, 75, 75, "recorded"),
    ("s15", "panel-7", "wheel-4", "quinn", 85, 85, 85, "recorded"),
    ("s16", "panel-7", "wheel-4", "mia", 65, 75, 85, "recorded"),
]  # fmt: skip


def seed_panels(seeded: SeedStore) -> None:
    make(seeded, "aging_room", "cave-big", name="Cave Big", capacity_wheels=50,
         temperature_mdeg=12000, humidity_bp=9000)  # fmt: skip
    for code, made_on, min_age, style, status in _WHEELS:
        seed_wheel(seeded, code, room="cave-big", made_on=made_on,
                   min_age_days=min_age, style=style)  # fmt: skip
        if status == "sold":
            seeded.move("cheese_wheel", code, "ready")
            seeded.move("cheese_wheel", code, "sold")
    for code, panel_on, chair, members, _status in _PANELS:
        seed_panel(seeded, code, panel_on=panel_on, chair=chair, member_count=members)
    for code, panel, wheel, scorer, app, tex, flav, _status in _SCORES:
        seed_score(seeded, code, panel=panel, wheel=wheel, scorer=scorer,
                   appearance_score=app, texture_score=tex, flavour_score=flav)  # fmt: skip
    for code, _on, _chair, _members, status in _PANELS:
        if status != "scheduled":
            seeded.move("grading_panel", code, status)
    for code, *_rest, status in _SCORES:
        if status == "void":
            seeded.move("panel_score", code, "void")


def _section(report: dict[str, object], name: str) -> dict[str, object]:
    found = report[name]
    assert isinstance(found, dict)
    return found


def _dist(count: int, total: int, mean: int, median: int, low: int, high: int) -> dict:
    return {"count": count, "total": total, "mean": mean, "median": median,
            "min": low, "max": high}  # fmt: skip


def test_panel_cohort_chairs_and_cadence(seeded: SeedStore) -> None:
    seed_panels(seeded)
    panels = _section(panel_analytics_report(seeded, "2026-09"), "panels")
    assert (panels["count"], panels["cancelled"], panels["held_bp"]) == (6, 1, 6667)
    assert panels["by_status"] == {"held": 4, "scheduled": 2}
    assert panels["by_weekday"] == {"friday": 1, "saturday": 4, "sunday": 1}
    assert (panels["active_days"], panels["declared_member_places"]) == (6, 15)
    assert panels["day_gaps"] == _dist(5, 21, 4, 5, 1, 7)
    assert panels["member_count"] == _dist(6, 15, 2, 2, 2, 4)
    assert panels["chair_cells"] == {
        "leo": {"panels": 2, "held": 2, "scheduled": 0, "member_places": 4,
                "scores": 3, "wheels": 1, "mean_score_tenths": 783},
        "mia": {"panels": 2, "held": 1, "scheduled": 1, "member_places": 6,
                "scores": 4, "wheels": 2, "mean_score_tenths": 795},
        "quinn": {"panels": 2, "held": 1, "scheduled": 1, "member_places": 5,
                  "scores": 6, "wheels": 3, "mean_score_tenths": 702},
    }  # fmt: skip
    assert panels["scheduled_still_open"] == [
        {"code": "panel-3", "days_since_panel": 17},
        {"code": "panel-5", "days_since_panel": 4},
    ]
    assert panels["held_without_scores"] == ["panel-6"]
    assert panels["cancelled_with_scores"] == ["panel-4"]


def test_completeness_short_excess_and_partial(seeded: SeedStore) -> None:
    seed_panels(seeded)
    done = _section(panel_analytics_report(seeded, "2026-09"), "completeness")
    # Expected: 3x2 + 2x2 + 2x1 + 4x0 + 2x0 + 2x1 = 14 cells, 13 recorded.
    assert (done["expected_cells"], done["recorded_cells"]) == (14, 13)
    assert (done["shortfall_cells"], done["completeness_bp"]) == (1, 9286)
    assert done["panels_full"] == ["panel-2"]
    assert done["panels_short_scorers"] == [
        {"panel": "panel-3", "declared": 2, "scorers": 1},
        {"panel": "panel-5", "declared": 4, "scorers": 0},
        {"panel": "panel-6", "declared": 2, "scorers": 0},
    ]
    assert done["panels_excess_scorers"] == [{"panel": "panel-7", "declared": 2, "scorers": 3}]
    assert done["panels_partial_wheels"] == ["panel-1"]
    assert done["wheels_per_panel"] == _dist(6, 6, 1, 1, 0, 2)
    assert done["scorers_per_panel"] == _dist(6, 9, 1, 1, 0, 3)


def test_scores_aspects_and_disagreement(seeded: SeedStore) -> None:
    seed_panels(seeded)
    scores = _section(panel_analytics_report(seeded, "2026-09"), "scores")
    assert (scores["recorded"], scores["void_scores"]) == (13, 2)
    assert (scores["scores_on_cancelled"], scores["orphan_scores"]) == (1, [])
    assert scores["overall_mean_tenths"] == 749  # 2924 x10 / 39, floored
    assert scores["score_total"] == _dist(13, 2924, 224, 225, 100, 300)
    aspects = scores["aspects"]
    assert isinstance(aspects, dict)
    assert aspects["appearance"] == {"marks": _dist(13, 932, 71, 75, 0, 100),
                                     "mean_tenths": 716, "below_50": 1,
                                     "perfect_100": 1}  # fmt: skip
    assert aspects["texture"]["mean_tenths"] == 758
    assert aspects["flavour"]["mean_tenths"] == 773
    assert (scores["weakest_aspect"], scores["strongest_aspect"]) == ("appearance", "flavour")
    assert scores["perfect_scores"] == ["s4"]
    assert scores["zero_aspect_scores"] == ["s5"]
    assert (scores["panel_wheel_groups"], scores["single_scorer_groups"]) == (6, 1)
    assert scores["spread"] == _dist(5, 368, 73, 30, 6, 200)
    assert scores["widest_disagreement"] == {
        "panel": "panel-1",
        "wheel": "wheel-2",
        "spread": 200,
        "scorers": 2,
    }


def test_scorer_leniency_and_wheel_cover(seeded: SeedStore) -> None:
    seed_panels(seeded)
    report = panel_analytics_report(seeded, "2026-09")
    scorers = _section(report, "scorers")
    assert scorers["cells"] == {
        "leo": {"scores": 2, "panels": 2, "wheels": 2, "mean_score_tenths": 625,
                "deviation_tenths": -124, "share_bp": 1538},
        "mia": {"scores": 5, "panels": 3, "wheels": 4, "mean_score_tenths": 699,
                "deviation_tenths": -50, "share_bp": 3846},
        "quinn": {"scores": 6, "panels": 4, "wheels": 4, "mean_score_tenths": 833,
                  "deviation_tenths": 84, "share_bp": 4615},
    }  # fmt: skip
    assert scorers["repeat_scorers"] == ["leo", "mia", "quinn"]
    assert scorers["top_scorer"] == {"name": "quinn", "scores": 6, "share_bp": 4615}
    assert scorers["chair_scored_own_panel"] == [
        {"panel": "panel-1", "chair": "quinn"},
        {"panel": "panel-2", "chair": "mia"},
        {"panel": "panel-3", "chair": "quinn"},
        {"panel": "panel-7", "chair": "leo"},
    ]
    assert scorers["chairs_who_scored"] == 3
    wheels = _section(report, "wheels")
    assert wheels["cells"]["wheel-1"] == {"panels": 2, "scores": 5, "mean_score_tenths": 798}
    assert wheels["repeat_wheels"] == ["wheel-1", "wheel-4"]
    assert wheels["by_wheel_status"] == {"aging": 3, "sold": 1}
    assert wheels["terminal_wheels_scored"] == ["wheel-3"]
    assert wheels["age_at_panel_days"] == _dist(6, 499, 83, 87, 16, 134)
    assert wheels["under_min_age"] == [
        {"panel": "panel-1", "wheel": "wheel-2", "age_days": 16, "min_age_days": 60}
    ]
    assert wheels["by_style"]["cheddar"] == {"wheels": 2, "scores": 7, "mean_score_tenths": 773}
    assert wheels["by_style"]["unstated"]["wheels"] == 1


def test_previous_empty_gaps_and_invalid(seeded: SeedStore) -> None:
    seed_panels(seeded)
    report = panel_analytics_report(seeded, "2026-09")
    assert report["previous"] == {
        "panels": 1, "held_bp": 10000, "held_bp_delta_bp": -3333, "scores": 2,
        "scores_delta_bp": 55000, "mean_score_tenths": 750,
        "mean_tenths_delta_bp": -13}  # fmt: skip
    empty = panel_analytics_report(seeded, "2026-11")
    assert _section(empty, "panels")["count"] == 0
    assert _section(empty, "scores")["overall_mean_tenths"] is None
    assert _section(empty, "scores")["weakest_aspect"] is None
    assert _section(empty, "completeness")["completeness_bp"] is None
    assert empty["gaps"] == {
        "duration_minutes": None, "blind_tasting": None,
        "scorer_qualification": None, "comments": None,
        "serving_temperature_mdeg": None}  # fmt: skip
    basis = empty["basis"]
    assert isinstance(basis, dict) and "member_count x wheels" in str(basis["completeness"])
    with refuses("invalid_period"):
        panel_analytics_report(seeded, "2026-9")


def test_panel_analytics_cli(cli_admin: Cli) -> None:
    aging = cli_admin.group("aging")
    out = aging.json("panel-analytics", "2026-09")
    assert out["panels"]["count"] == 0
    aging.add("grading-panel", "panel-cli", panel_on="2026-09-05", chair="quinn",
               member_count=2)  # fmt: skip
    out = aging.json("panel-analytics", "2026-09")
    assert out["panels"]["count"] == 1
    assert out["completeness"]["panels_short_scorers"] == [
        {"panel": "panel-cli", "declared": 2, "scorers": 0}
    ]
