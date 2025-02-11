"""Subscription fulfilment: box lines, waves, preferences, churn."""

from __future__ import annotations

from datetime import date

from conftest import MAKER, QA, Cli, SeedStore, refuses, seeder
from test_market import seed_subscription

from creamline.domain_fulfilment_reports import (
    assignment_board,
    box_content_report,
    churn_report,
    preference_register,
    wave_report,
)

seed_wave = seeder(
    "fulfilment_wave",
    {
        "wave_on": "2026-06-08",
        "capacity_boxes": 60,
        "planned_boxes": 42,
        "carrier": "Northgate Logistics",
    },
    code="wave-1",
)
seed_line = seeder(
    "box_content_line",
    {"box": "box-1", "product_name": "Clothbound Cheddar", "units": 2, "unit_weight_grams": 500},
    code="line-1",
)
seed_assignment = seeder(
    "wave_assignment",
    {"wave": "wave-1", "subscription": "sub-1", "sequence": 1},
    code="assign-1",
)
seed_preference = seeder(
    "member_preference",
    {
        "subscription": "sub-1",
        "preference_type": "no_blue",
        "note": "blue makes the whole box smell, sorry",
        "recorded_on": "2026-06-01",
    },
    code="pref-1",
)
seed_churn = seeder(
    "churn_survey",
    {
        "subscription": "sub-1",
        "surveyed_on": "2026-06-20",
        "reason": "too_much_cheese",
        "satisfaction_score": 8,
        "would_return": 1,
        "comment": "loved it, fridge could not keep up",
    },
    code="churn-1",
)


def _box(seeded: SeedStore) -> None:
    seed_subscription(seeded)
    seeded.make(
        "subscription_box",
        "box-1",
        subscription="sub-1",
        packed_on="2026-06-08",
        units=4,
        price_cents=4500,
    )


def test_box_lines_account_for_units(seeded: SeedStore) -> None:
    _box(seeded)
    seed_line(seeded)
    with refuses("box_line_product_duplicated"):
        seed_line(seeded, "line-again", units=1)
    with refuses("box_line_units_exceed_box"):
        seed_line(seeded, "line-over", product_name="Washed Rind", units=3)
    seed_line(seeded, "line-2", product_name="Washed Rind", units=2, unit_weight_grams=350)
    seeded.transition("box_content_line", "line-1", "verified", QA)
    report = box_content_report(seeded, "box-1")
    assert report["accounted_units"] == 4
    assert report["unaccounted_units"] == 0
    assert report["complete"] is True
    assert report["total_weight_grams"] == 1700
    assert report["verified_lines"] == 1
    assert report["lines"][0]["product_name"] == "Clothbound Cheddar"
    seeded.transition("box_content_line", "line-2", "removed", MAKER)
    reopened = box_content_report(seeded, "box-1")
    assert reopened["unaccounted_units"] == 2
    assert reopened["complete"] is False


def test_wave_capacity_and_honest_dispatch(seeded: SeedStore) -> None:
    with refuses("wave_planned_exceeds_capacity"):
        seed_wave(seeded, "wave-over", planned_boxes=61)
    with refuses("wave_packed_exceeds_planned"):
        seed_wave(seeded, "wave-packed", packed_boxes=43)
    seed_wave(seeded)
    seeded.transition("fulfilment_wave", "wave-1", "packing", MAKER)
    with refuses("wave_nothing_packed"):
        seeded.transition("fulfilment_wave", "wave-1", "partially_dispatched", MAKER)
    seeded.update("fulfilment_wave", "wave-1", {"packed_boxes": 40}, MAKER)
    with refuses("wave_not_fully_packed"):
        seeded.transition("fulfilment_wave", "wave-1", "dispatched", MAKER)
    seeded.transition("fulfilment_wave", "wave-1", "partially_dispatched", MAKER)
    seeded.update("fulfilment_wave", "wave-1", {"packed_boxes": 42}, MAKER)
    dispatched = seeded.transition("fulfilment_wave", "wave-1", "dispatched", MAKER)
    assert dispatched["status"] == "dispatched"
    report = wave_report(seeded, "2026-06")
    assert report["planned_boxes"] == 42
    assert report["packed_bp"] == 10000
    assert report["dispatched"] == 1
    assert report["waves"][0]["bench_utilisation_bp"] == 7000


def test_assignment_slots_sequence_and_shipping(seeded: SeedStore) -> None:
    _box(seeded)
    seed_wave(seeded)
    seed_assignment(seeded)
    seed_subscription(seeded, "sub-2")
    with refuses("assignment_subscription_duplicated"):
        seed_assignment(seeded, "assign-again", sequence=2)
    with refuses("assignment_sequence_taken"):
        seed_assignment(seeded, "assign-seq", subscription="sub-2", sequence=1)
    seed_assignment(seeded, "assign-2", subscription="sub-2", sequence=2)
    with refuses("assignment_wave_not_packing"):
        seeded.transition("wave_assignment", "assign-1", "packed", MAKER)
    seeded.transition("fulfilment_wave", "wave-1", "packing", MAKER)
    seeded.transition("wave_assignment", "assign-1", "packed", MAKER)
    with refuses("assignment_box_missing"):
        seeded.transition("wave_assignment", "assign-1", "shipped", MAKER)
    seeded.update("wave_assignment", "assign-1", {"box": "box-1"}, MAKER)
    shipped = seeded.transition("wave_assignment", "assign-1", "shipped", MAKER)
    assert shipped["status"] == "shipped"
    with refuses("assignment_hold_reason_missing"):
        seeded.transition("wave_assignment", "assign-2", "held", MAKER)
    seeded.update("wave_assignment", "assign-2", {"hold_reason": "member on holiday"}, MAKER)
    seeded.transition("wave_assignment", "assign-2", "held", MAKER)
    board = assignment_board(seeded, "wave-1")
    assert board["by_status"] == {"shipped": 1, "held": 1}
    assert board["held"] == ["assign-2"]
    assert board["next_to_pack"] is None
    assert board["assignments"][0]["customer"] == "deli"
    report = wave_report(seeded, "2026-06")
    assert report["held_assignments"] == 1
    assert report["waves"][0]["assignments_by_status"] == {"shipped": 1, "held": 1}
