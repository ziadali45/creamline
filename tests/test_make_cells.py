"""Make-process cells: step, maker, style, vat, weekday figures."""

from __future__ import annotations

from conftest import ADMIN, MAKER, SeedStore
from test_make_analytics import _make_scenario


def test_step_cells_timing_and_readings(seeded: SeedStore) -> None:
    report = _make_scenario(seeded)
    by_step = report["by_step"]
    fill = by_step["fill"]
    assert fill["steps"] == 3
    assert fill["sheets_missing"] == 0
    assert fill["planned_minutes"] == 85
    assert fill["actual_minutes"] == 85
    assert fill["overrun_bp"] == 0
    assert fill["temperature_mdeg_recorded"] == 3
    assert fill["temperature_mdeg_mean"] == 31166
    assert fill["ph_milli_mean"] == 6650
    assert fill["batches"] == 3
    assert fill["done_share_bp"] == 10000
    assert fill["pending"] == 0
    culture = by_step["culture"]
    assert culture["overrun_minutes"] == 8
    assert culture["overrun_bp"] == 1455
    assert culture["temperature_mdeg_coverage_bp"] == 3333
    assert culture["sequence_positions"]["max"] == 3
    rennet = by_step["rennet"]
    assert rennet["skipped"] == 1
    assert rennet["overrun_bp"] == 1765
    cut = by_step["cut"]
    assert cut["sheets_missing"] == 1
    assert cut["skipped_share_bp"] == 5000
    assert cut["temperature_mdeg_recorded"] == 0
    assert cut["temperature_mdeg_mean"] is None
    brine = by_step["brine"]
    assert brine["pending"] == 1
    assert brine["planned_minutes"] == 100
    assert brine["overrun_bp"] == -1000
    cook = by_step["cook"]
    assert cook["overrun_minutes"] == 20
    assert cook["overrun_bp"] == 1818
    assert cook["temperature_mdeg_mean"] == 37500
    drain = by_step["drain"]
    assert drain["ph_milli_coverage_bp"] == 5000
    assert drain["ph_milli_mean"] == 6000


def test_maker_style_vat_weekday_cells(seeded: SeedStore) -> None:
    report = _make_scenario(seeded)
    mia = report["by_maker"][MAKER]
    assert mia["sheets"] == 2
    assert mia["sheets_verified"] == 1
    assert mia["verified_share_bp"] == 5000
    assert mia["steps"] == 12
    assert mia["overrun_minutes"] == 47
    assert mia["overrun_bp"] == 1403
    assert mia["mean_actual_minutes"] == 42
    ada = report["by_maker"][ADMIN]
    assert ada["sheets"] == 1
    assert ada["overrun_bp"] == -548
    assert ada["mean_actual_minutes"] == 43
    assert mia["pending"] == 1
    assert mia["temperature_mdeg_recorded"] == 6
    assert ada["temperature_mdeg_mean"] == 25166
    cheddar = report["by_style"]["cheddar"]
    assert cheddar["batches"] == 2
    assert cheddar["done_share_bp"] == 7500
    assert cheddar["skipped_share_bp"] == 1667
    brie = report["by_style"]["brie"]
    assert brie["done_share_bp"] == 8889
    assert report["by_vat"]["vat-1"]["steps"] == 12
    assert report["by_vat"]["vat-2"]["overrun_minutes"] == -20
    tuesday = report["by_weekday"]["tuesday"]
    assert tuesday["batches"] == 1
    assert tuesday["overrun_bp"] == 1474
    assert report["by_weekday"]["monday"]["steps"] == 3
    assert report["by_vat"]["vat-1"]["batches"] == 2
    assert report["by_vat"]["vat-2"]["temperature_mdeg_mean"] == 25166
    assert cheddar["sheets"] == 2
    assert mia["skipped"] == 2
    assert ada["skipped"] == 1
    assert report["by_weekday"]["wednesday"]["actual_minutes"] == 345
    assert cheddar["done"] == 9
    assert cheddar["skipped"] == 2
    assert brie["pending"] == 0
    assert report["by_vat"]["vat-1"]["pending"] == 1
    assert report["by_weekday"]["tuesday"]["skipped_share_bp"] == 1111
    assert report["by_weekday"]["monday"]["done_share_bp"] == 6667
