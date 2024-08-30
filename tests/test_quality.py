"""Quality area: competition entries, sensory panels and scores."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses, seeder
from test_aging import seed_wheel

from creamline.domain_quality import attribute_averages, medal_table

seed_entry = seeder(
    "competition_entry",
    {
        "wheel": "wheel-1",
        "competition": "National Cheese Awards",
        "category": "mature cheddar",
        "entered_on": "2026-06-01",
    },
)

seed_panel = seeder(
    "sensory_panel",
    {"held_on": "2026-06-10", "product_name": "cheddar", "panellists": 3},
    code="panel-1",
)


def test_one_live_entry_per_wheel_per_competition(seeded: SeedStore) -> None:
    seed_wheel(seeded)
    seed_entry(seeded, "entry-1")
    with refuses("wheel_already_entered"):
        seed_entry(seeded, "entry-2", category="vintage cheddar")
    seed_entry(seeded, "entry-2", competition="Regional Show")
    seeded.move("competition_entry", "entry-1", "withdrawn")
    seed_entry(seeded, "entry-3")
    seeded.update("competition_entry", "entry-3", {"medal": "gold"}, "maker")
    seeded.move("competition_entry", "entry-3", "judged")
    seeded.move("competition_entry", "entry-2", "judged")
    assert medal_table(seeded) == {"gold": 1, "silver": 0, "bronze": 0, "none": 1}


def test_sensory_scores_unique_and_averaged(seeded: SeedStore) -> None:
    seed_panel(seeded)
    for panellist, score in (("ana", 80), ("ben", 90), ("cid", 85)):
        seeded.make(
            "sensory_score",
            f"score-{panellist}",
            panel="panel-1",
            panellist=panellist,
            attribute="flavour",
            score=score,
        )
    with refuses("score_already_recorded"):
        seeded.make(
            "sensory_score",
            "score-ana-2",
            panel="panel-1",
            panellist="ana",
            attribute="flavour",
            score=70,
        )
    assert attribute_averages(seeded) == {}  # panel not held yet
    seeded.move("sensory_panel", "panel-1", "held")
    averages = attribute_averages(seeded)
    assert averages["flavour"] == {"scores": 3, "average_tenths": 850}
    seeded.make(
        "sensory_score",
        "score-ana-tex",
        panel="panel-1",
        panellist="ana",
        attribute="texture",
        score=60,
    )
    seeded.move("sensory_score", "score-ana-tex", "void")
    assert "texture" not in attribute_averages(seeded)


def test_cancelled_panel_refuses_scores(seeded: SeedStore) -> None:
    seed_panel(seeded)
    seeded.move("sensory_panel", "panel-1", "cancelled")
    with refuses("panel_cancelled"):
        seeded.make(
            "sensory_score",
            "score-1",
            panel="panel-1",
            panellist="ana",
            attribute="overall",
            score=50,
        )


def test_quality_cli(cli_admin: Cli) -> None:
    cli_admin.add(
        "quality",
        "sensory-panel",
        "panel-1",
        held_on="2026-06-10",
        product_name="cheddar",
        panellists=2,
    )
    cli_admin.add(
        "quality",
        "sensory-score",
        "score-ana",
        panel="panel-1",
        panellist="ana",
        attribute="overall",
        score=88,
    )
    cli_admin.run("quality", "sensory-panel", "transition", "panel-1", "held")
    averages = cli_admin.json("quality", "attribute-averages")
    assert averages["attributes"]["overall"]["average_tenths"] == 880
    medals = cli_admin.json("quality", "medals")
    assert medals["judged"] == 0
    summary = cli_admin.json("quality", "summary")
    assert summary["panels_by_status"]["held"] == 1
