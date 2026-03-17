"""Intake dock analytics: exact flow, headroom, test, notice, slot figures."""

from __future__ import annotations

from conftest import ADMIN, MAKER, QA, Cli, SeedStore, refuses_period
from test_intake import seed_load
from test_suppliers import seed_slot, seed_supplier

from creamline.domain_intake_analytics import intake_dock_report

_FIELDS = ("supplier", "received_on", "volume_ml", "temperature_mdeg", "fat_bp",
           "protein_bp", "somatic_cell_count", "bacterial_count", "antibiotic",
           "tanker", "seal_number")  # fmt: skip
_LOADS = (
    ("load-a", "hill-farm", "2026-06-01", 4_000_000, 4200, 390, 330, 180_000, 40_000,
     "negative", "tanker-1", "seal-1"),
    ("load-b", "hill-farm", "2026-06-01", 2_000_000, 5400, 380, 325, 360_000, 85_000,
     "negative", "tanker-1", "seal-2"),
    ("load-c", "hill-farm", "2026-06-06", 1_000_000, 7200, 0, 330, 500_000, 120_000,
     "positive", "tanker-2", "seal-1"),
    ("load-d", "vale-farm", "2026-06-07", 3_000_000, 3000, 400, 340, 100_000, 20_000,
     "pending", "", ""),
    ("load-e", "hill-farm", "2026-06-08", 5_000_000, 6000, 370, 320, 400_000, 100_000,
     "negative", "tanker-3", "seal-3"),
    ("load-f", "vale-farm", "2026-06-07", 500_000, 4500, 360, 310, 200_000, 50_000,
     "negative", "tanker-2", "seal-4"),
    ("load-g", "hill-farm", "2026-06-09", 700_000, 4000, 385, 328, 150_000, 30_000,
     "negative", "tanker-3", "seal-5"),
    ("load-may", "hill-farm", "2026-05-31", 2_500_000, 4100, 388, 329, 170_000, 35_000,
     "negative", "tanker-9", "seal-9"),
)  # fmt: skip
_MOVES = {"load-a": ("accepted",), "load-b": ("accepted",), "load-c": ("rejected",),
          "load-e": ("accepted",), "load-f": ("accepted",),
          "load-g": ("accepted", "processed", "archived"), "load-may": ("accepted",)}  # fmt: skip
_TESTS = (
    ("test-a1", "load-a", "2026-06-01", "fat", 390, 1, "verified"),
    ("test-a2", "load-a", "2026-06-02", "fat", 392, 1, None),
    ("test-b1", "load-b", "2026-06-03", "bacterial", 85_000, 0, None),
    ("test-c1", "load-c", "2026-06-05", "antibiotic", 1, 0, None),
    ("test-e1", "load-e", "2026-06-08", "temperature", 6000, 1, "verified"),
    ("test-f1", "load-f", "2026-06-09", "somatic_cell", 200_000, 1, None),
    ("test-d1", "load-d", "2026-06-07", "fat", 400, 1, "void"),
)  # fmt: skip
_NOTICES = (
    ("notice-c1", "load-c", "2026-06-07", "returned"),
    ("notice-c2", "load-c", "2026-06-08", "destroyed"),
    ("notice-a1", "load-a", "2026-06-02", "held"),
)  # fmt: skip


def _intake_scenario(seeded: SeedStore) -> dict:
    seed_supplier(seeded)
    for code in ("vale-farm", "moor-farm"):
        seeded.make("supplier", code, name=code.title())
        seeded.move("supplier", code, "active", ADMIN)
    for code, *rest in _LOADS:
        seed_load(seeded, code, **dict(zip(_FIELDS, rest, strict=True)))
    for code, intake, notified, disposition in _NOTICES:
        seeded.make("rejection_notice", code, QA, intake=intake, reason="dock finding",
                    notified_on=notified, disposition=disposition)  # fmt: skip
    for code, targets in _MOVES.items():
        for target in targets:
            seeded.move("milk_intake", code, target, QA)
    for code, intake, tested, kind, value, passed, target in _TESTS:
        seeded.make("intake_test", code, intake=intake, tested_on=tested, test_type=kind,
                    result_value=value, passed=passed)  # fmt: skip
        if target:
            seeded.move("intake_test", code, target, QA if target == "verified" else MAKER)
    seed_slot(seeded, "hill-mon", capacity_ml=5_000_000)
    seed_slot(seeded, "hill-sat", weekday="saturday", window_start="06:00",
              window_end="08:00", capacity_ml=800_000)  # fmt: skip
    seed_slot(seeded, "moor-wed", supplier="moor-farm", weekday="wednesday",
              window_start="05:00", window_end="06:00")  # fmt: skip
    return intake_dock_report(seeded, "2026-06")


def test_dock_flow_and_identity(seeded: SeedStore) -> None:
    report = _intake_scenario(seeded)
    assert (report["loads"], report["volume_ml"]) == (7, 16_200_000)
    assert report["by_status"]["accepted"] == {"loads": 4, "volume_ml": 11_500_000,
                                               "volume_share_bp": 7099}  # fmt: skip
    assert (report["by_status"]["archived"]["loads"], report["paid"]["volume_share_bp"]) == (
        1,
        7099,
    )
    size, paid_size = report["load_size_ml"], report["paid_load_size_ml"]
    assert (size["mean"], size["median"], paid_size["mean"], paid_size["median"]) == (
        2_314_285, 2_000_000, 2_875_000, 3_000_000)  # fmt: skip
    daily = report["daily"]
    assert (daily["calendar_days"], daily["active_days"], daily["busiest_day"],
            daily["busiest_day_loads"], daily["busiest_day_volume_ml"]) == (
        30, 5, "2026-06-01", 2, 6_000_000)  # fmt: skip
    assert (daily["weekend_volume_ml"], daily["weekend_volume_share_bp"]) == (4_500_000, 2778)
    monday = daily["by_weekday"][0]
    assert (monday["weekday"], monday["loads"], monday["volume_share_bp"]) == ("monday", 3, 6790)
    identity = report["identity"]
    assert (identity["distinct_tankers"], identity["unnamed_tanker_loads"],
            identity["busiest_tanker"], identity["busiest_tanker_volume_ml"]) == (
        3, ["load-d"], "tanker-1", 6_000_000)  # fmt: skip
    assert (identity["sealed_loads"], identity["seal_coverage_bp"]) == (6, 8571)
    assert identity["duplicate_seals"] == [{"seal_number": "seal-1", "loads": ["load-a", "load-c"]}]
    assert report["loads_vs_previous"] == {"current": 7, "previous": 1, "delta": 6,
                                           "delta_bp": 60_000}  # fmt: skip
    assert (report["volume_vs_previous"]["delta_bp"],
            report["paid_volume_vs_previous"]["delta_bp"]) == (54_800, 36_000)  # fmt: skip
    assert report["arrival_window_adherence_bp"] is None
    assert "arrival clock" in report["basis"]["arrival_window_adherence_bp"]


def test_dock_headroom_tests_notices_slots(seeded: SeedStore) -> None:
    report = _intake_scenario(seeded)
    acceptance = report["acceptance"]
    kinds = {name: cell["loads"] for name, cell in acceptance["by_kind"].items()}
    assert kinds == {"supplier_inactive": 0, "temperature": 1, "antibiotic": 2,
                     "somatic_cell": 1, "bacterial": 1, "composition_missing": 1}  # fmt: skip
    assert (acceptance["clean_loads"], acceptance["clean_share_bp"],
            acceptance["failures_per_load"]["max"]) == (5, 7143, 5)  # fmt: skip
    assert (acceptance["failing_received_loads"], acceptance["failing_paid_loads"],
            acceptance["fat_missing_loads"]) == (["load-d"], [], ["load-c"])  # fmt: skip
    temp = acceptance["limits"]["temperature"]
    assert (temp["utilisation_bp"]["mean"], temp["utilisation_bp"]["median"],
            temp["near_limit_loads"], temp["over_limit_loads"], temp["worst_load"]) == (
        8166, 7500, ["load-b", "load-e"], ["load-c"], "load-c")  # fmt: skip
    assert acceptance["antibiotic"]["negative"]["volume_ml"] == 12_200_000
    tests = report["tests"]
    assert (tests["tests"], tests["void_tests"], tests["loads_tested"],
            tests["test_coverage_bp"]) == (6, 1, 5, 7143)  # fmt: skip
    assert (tests["by_type"]["fat"]["pass_bp"], tests["by_type"]["fat"]["verified_bp"],
            tests["by_type"]["bacterial"]["pass_bp"]) == (10_000, 5000, 0)  # fmt: skip
    assert (
        tests["untested_loads"],
        tests["failed_tests_on_paid_loads"],
        tests["repeat_load_type_pairs"],
    ) == (["load-d", "load-g"], ["load-b"], ["load-a:fat"])
    assert (tests["lag_days"]["total"], tests["same_day"], tests["before_received"]) == (
        4, 2, ["test-c1"])  # fmt: skip
    notices = report["notices"]
    assert (notices["notices"], notices["rejected_with_notice_bp"],
            notices["rejected_without_notice"]) == (3, 10_000, [])  # fmt: skip
    assert notices["by_disposition"]["held"] == {"notices": 1, "loads": 1, "volume_ml": 4_000_000}
    assert (notices["notices_on_unrejected_loads"], notices["multiple_notice_loads"],
            notices["lag_days"]["mean"]) == (["load-a"], ["load-c"], 1)  # fmt: skip
    slots = report["slots"]
    assert (slots["active_slots"], slots["slots_without_capacity"],
            slots["weekly_window_minutes"]) == (3, ["moor-wed"], 300)  # fmt: skip
    assert (slots["expected_capacity_ml"], slots["slotted_volume_ml"],
            slots["capacity_utilisation_bp"]) == (28_200_000, 12_000_000, 4255)  # fmt: skip
    assert (slots["unslotted_loads"], slots["unslotted_volume_ml"]) == (3, 4_200_000)
    assert [(row["date"], row["excess_ml"]) for row in slots["over_capacity_supplier_days"]] == [
        ("2026-06-01", 1_000_000),
        ("2026-06-06", 200_000),
    ]
    assert (slots["delivering_without_slot"], slots["slotted_not_delivering"]) == (
        ["vale-farm"], ["moor-farm"])  # fmt: skip


def test_dock_empty_period(seeded: SeedStore) -> None:
    empty = intake_dock_report(seeded, "2026-06")
    assert (empty["loads"], empty["daily"]["active_days"], empty["paid"]["volume_share_bp"],
            empty["slots"]["capacity_utilisation_bp"]) == (0, 0, None, None)  # fmt: skip
    refuses_period(lambda: intake_dock_report(seeded, "2026/06"))


def test_dock_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("intake").json("dock-analytics", "2026-06")
    assert (result["loads"], result["dock_bay_utilisation_bp"]) == (0, None)
