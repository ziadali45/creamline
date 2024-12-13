"""Quality depth: critical lots, retained weights, elapsed proof, pass flags."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import Cli, SeedStore, refuses, seeder
from test_packaging import seed_lot

from creamline.domain_quality_depth import (
    complaints_report,
    composition_report,
    retained_samples,
    shelf_life_report,
)

seed_complaint = seeder(
    "customer_complaint",
    {
        "complainant": "Deli Co",
        "received_on": "2026-06-05",
        "product_name": "Aged Cheddar 500g",
        "lot_reference": "lot-1",
        "category": "quality",
        "severity": "major",
        "description": "Bitter aftertaste across the case",
    },
    code="comp-1",
)
seed_retained = seeder(
    "retained_sample",
    {
        "finished_lot": "lot-1",
        "sampled_on": "2026-06-02",
        "quantity_grams": 500,
        "storage_location": "retained fridge",
        "retain_until": "2026-12-02",
    },
    code="ret-1",
)
seed_shelf = seeder(
    "shelf_life_test",
    {
        "product_name": "Aged Cheddar 500g",
        "started_on": "2026-01-01",
        "target_days": 90,
        "storage_mdeg": 4000,
        "packs_tested": 12,
    },
    code="shelf-1",
)
seed_composition = seeder(
    "composition_result",
    {
        "sample_reference": "S-100",
        "test_type": "moisture",
        "sampled_on": "2026-06-10",
        "result_milli": 38500,
        "limit_milli": 39000,
        "within_spec": 1,
        "lab_name": "County Lab",
    },
    code="lab-1",
)


def test_critical_complaint_needs_lot_and_resolution_stamps(seeded: SeedStore) -> None:
    seed_complaint(seeded)
    with refuses("complaint_lot_required"):
        seed_complaint(
            seeded, "comp-crit", severity="critical", lot_reference=None, category="foreign_body"
        )
    with refuses("complaint_severity_floor"):
        seed_complaint(seeded, "comp-fb", severity="minor", category="foreign_body")
    seed_complaint(
        seeded,
        "comp-crit",
        severity="critical",
        category="foreign_body",
        description="Blue plastic fragment in one pack",
    )
    seeded.move("customer_complaint", "comp-1", "investigating")
    resolved = seeded.move("customer_complaint", "comp-1", "resolved")
    assert resolved["resolved_on"] == date.today().isoformat()
    report = complaints_report(seeded, "2026-06")
    assert report["complaints"] == 2
    assert report["by_severity"] == {"major": 1, "critical": 1}
    assert report["foreign_body_count"] == 1
    assert [row["code"] for row in report["open_critical"]] == ["comp-crit"]  # type: ignore[union-attr]
    assert report["resolved_count"] == 1
    assert report["lots_named"] == 1


def test_retained_sample_bounded_by_lot(seeded: SeedStore) -> None:
    seed_lot(seeded, "lot-1", units=100)  # 500g units, packed date from seeder
    lot = seeded.get("finished_lot", "lot-1")
    seed_retained(seeded, sampled_on=lot["packed_on"])
    with refuses("retained_exceeds_lot"):
        seed_retained(seeded, "ret-big", quantity_grams=50_001, sampled_on=lot["packed_on"])
    with refuses("retained_window"):
        seed_retained(seeded, "ret-window", sampled_on="2026-06-02", retain_until="2026-06-02")
    packed = date.fromisoformat(str(lot["packed_on"]))
    seed_retained(
        seeded,
        "ret-old",
        sampled_on=lot["packed_on"],
        retain_until=(packed + timedelta(days=30)).isoformat(),
        quantity_grams=250,
    )
    report = retained_samples(seeded, packed + timedelta(days=60))
    assert report["stored_count"] == 2
    assert report["stored_grams"] == 750
    assert [row["code"] for row in report["disposal_overdue"]] == ["ret-old"]  # type: ignore[union-attr]
    assert report["lots_covered"] == 1
    seeded.move("retained_sample", "ret-old", "disposed")
    assert retained_samples(seeded, packed + timedelta(days=60))["disposal_overdue"] == []


def test_shelf_life_pass_needs_elapsed_target(seeded: SeedStore) -> None:
    recent = (date.today() - timedelta(days=10)).isoformat()
    seed_shelf(seeded, "shelf-recent", started_on=recent, target_days=90)
    with refuses("shelf_life_not_elapsed"):
        seeded.move("shelf_life_test", "shelf-recent", "passed")
    seed_shelf(seeded)  # started 2026-01-01, 90-day target long elapsed
    assert seeded.move("shelf_life_test", "shelf-1", "passed")["status"] == "passed"
    seed_shelf(
        seeded, "shelf-fail", product_name="Soft Brie 200g", started_on=recent, target_days=45
    )
    seeded.move("shelf_life_test", "shelf-fail", "failed")
    report = shelf_life_report(seeded, date.today())
    assert report["running_count"] == 1
    running = report["running"][0]  # type: ignore[index]
    assert running["elapsed_days"] == 10
    assert running["progress_bp"] == 1111  # 10 of 90 days
    assert report["passed_count"] == 1
    assert report["failed_count"] == 1
    assert report["longest_proven_days"] == 90
    assert report["products_proven"] == ["Aged Cheddar 500g"]


def test_composition_pass_flag_must_agree(seeded: SeedStore) -> None:
    seed_composition(seeded)
    with refuses("composition_pass_contradiction"):
        seed_composition(seeded, "lab-2", result_milli=39500)
    with refuses("composition_fail_contradiction"):
        seed_composition(seeded, "lab-3", within_spec=0)
    seed_composition(
        seeded,
        "lab-4",
        test_type="salt",
        result_milli=2100,
        limit_milli=2000,
        within_spec=0,
        sample_reference="S-101",
    )
    seed_composition(
        seeded,
        "lab-5",
        test_type="salt",
        result_milli=1800,
        limit_milli=2000,
        sample_reference="S-102",
    )
    report = composition_report(seeded, "2026-06")
    assert report["results"] == 3
    assert report["within_spec"] == 2
    assert report["pass_rate_bp"] == 6667
    by_type = {row["test_type"]: row for row in report["by_test_type"]}  # type: ignore[union-attr]
    assert by_type["moisture"]["pass_rate_bp"] == 10000
    assert by_type["salt"]["pass_rate_bp"] == 5000
    assert [row["code"] for row in report["failures"]] == ["lab-4"]  # type: ignore[union-attr]


def test_quality_depth_cli(cli_admin: Cli) -> None:
    quality = cli_admin.group("quality")
    quality.ok(
        "customer-complaint",
        "add",
        "--code",
        "comp-cli",
        "--complainant",
        "Deli Co",
        "--received-on",
        "2026-06-05",
        "--product-name",
        "Aged Cheddar 500g",
        "--lot-reference",
        "lot-9",
        "--category",
        "packaging",
        "--severity",
        "minor",
        "--description",
        "Seal split",
    )
    complaints = quality.json("complaints", "2026-06")
    assert complaints["complaints"] == 1
    assert complaints["by_category"] == {"packaging": 1}
    assert quality.json("retained-samples", "--on", "2026-06-20")["stored_count"] == 0
    assert quality.json("shelf-life", "--on", "2026-06-20")["running_count"] == 0
    assert quality.json("composition", "2026-06")["results"] == 0
