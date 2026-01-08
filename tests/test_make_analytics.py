"""Make-process analytics: cohort join, timing, sequence, readings."""

from __future__ import annotations

from conftest import ADMIN, MAKER, QA, Cli, SeedStore, refuses_period
from test_vats import ensure_big_vat, seed_batch

from creamline.domain_make_analytics import make_process_report
from creamline.specs_vats import MAKE_STEPS

# name, sequence, planned, actual, status, temperature, pH; code is s<sheet>-<name>
SHEET_1_STEPS = [
    ("fill", 1, 30, 35, "done", 32000, 6600),
    ("culture", 2, 20, 20, "done", 31000, 6500),
    ("rennet", 3, 45, 60, "done", 30500, 6400),
    ("cut", 4, 15, 12, "done", None, 6300),
    ("cook", 5, 60, 75, "done", 38000, 6200),
    ("drain", 6, 25, 25, "done", None, None),
    ("mould", 7, 40, 0, "skipped", None, None),
    ("press", 8, 90, 100, "done", 21000, 5400),
    ("brine", 9, 120, 0, "pending", None, None),
]
SHEET_2_STEPS = [
    ("fill", 1, 25, 20, "done", 30000, 6700),
    ("culture", 2, 15, 18, "done", None, 6600),
    ("rennet", 3, 40, 40, "done", 30000, 6500),
    ("cut", 4, 10, 0, "skipped", None, None),
    ("cook", 5, 50, 55, "done", 37000, 6100),
    ("drain", 6, 20, 22, "done", None, 6000),
    ("mould", 7, 35, 30, "done", 22000, 5600),
    ("press", 8, 80, 70, "done", 20000, 5500),
    ("brine", 9, 100, 90, "done", 12000, 5200),
]
SHEET_3_STEPS = [
    ("fill", 1, 30, 30, "done", 31500, 6650),
    ("rennet", 2, 45, 0, "skipped", None, None),
    ("culture", 3, 20, 25, "done", None, 6450),
]


def _seed_steps(store: SeedStore, sheet: str, steps: list[tuple]) -> None:
    for name, sequence, planned, actual, status, temperature, ph in steps:
        code = f"s{sheet[-1]}-{name}"
        values: dict[str, object] = dict(
            sheet=sheet,
            step_name=name,
            sequence=sequence,
            planned_minutes=planned,
            actual_minutes=actual,
        )
        if temperature is not None:
            values["temperature_mdeg"] = temperature
        if ph is not None:
            values["ph_milli"] = ph
        store.make("make_step", code, **values)
        if status != "pending":
            store.move("make_step", code, status)


def _seed_sheet(
    store: SeedStore,
    code: str,
    batch: str,
    maker: str,
    steps: list[tuple],
    flow: tuple[str, ...] = (),
) -> None:
    store.make("make_sheet", code, batch=batch, maker=maker)
    _seed_steps(store, code, steps)
    for target in flow:
        actor = QA if target == "verified" else MAKER
        store.move("make_sheet", code, target, actor=actor)


def _make_scenario(store: SeedStore) -> dict[str, object]:
    ensure_big_vat(store)
    store.make("cheese_vat", "vat-2", name="Vat 2", capacity_ml=5_000_000)
    seed_batch(store, "batch-1", started_on="2026-06-02")
    _seed_sheet(
        store, "sheet-1", "batch-1", MAKER, SHEET_1_STEPS, ("in_progress", "completed", "verified")
    )
    seed_batch(store, "batch-2", vat="vat-2", cheese_style="brie", started_on="2026-06-10")
    _seed_sheet(store, "sheet-2", "batch-2", ADMIN, SHEET_2_STEPS, ("in_progress", "completed"))
    seed_batch(store, "batch-3", started_on="2026-06-22")
    _seed_sheet(store, "sheet-3", "batch-3", MAKER, SHEET_3_STEPS, ("in_progress",))
    seed_batch(store, "batch-4", vat="vat-2", cheese_style="gouda", started_on="2026-06-15")
    _seed_sheet(store, "sheet-4", "batch-4", MAKER, [("fill", 1, 30, 99, "done", 33000, 6800)])
    store.move("vat_batch", "batch-4", "abandoned")
    seed_batch(store, "batch-5", started_on="2026-06-29")
    seed_batch(store, "batch-0", started_on="2026-05-06")
    may_steps = [
        ("fill", 1, 30, 40, "done", 32000, 6600),
        ("culture", 2, 20, 20, "done", None, 6500),
    ]
    _seed_sheet(store, "sheet-0", "batch-0", MAKER, may_steps, ("in_progress", "completed"))
    seed_batch(store, "batch-6", vat="vat-2", cheese_style="brie", started_on="2026-07-01")
    _seed_sheet(store, "sheet-6", "batch-6", ADMIN, [("fill", 1, 25, 25, "done", 30000, 6700)])
    return make_process_report(store, "2026-06")


def test_headline_cohort_and_timing(seeded: SeedStore) -> None:
    report = _make_scenario(seeded)
    assert list(report)[:2] == ["period", "basis"]
    headline = report["headline"]
    assert headline["batches"] == 4
    assert headline["abandoned_batches"] == 1
    assert headline["sheets"] == 3
    assert headline["sheets_by_status"] == {"completed": 1, "in_progress": 1, "verified": 1}
    assert headline["sheets_verified"] == 1
    assert headline["verified_share_bp"] == 3333
    assert headline["steps"] == 21
    assert headline["steps_done"] == 17
    assert headline["steps_skipped"] == 3
    assert headline["steps_pending"] == 1
    assert headline["done_share_bp"] == 8095
    assert headline["planned_minutes"] == 700
    assert headline["actual_minutes"] == 727
    assert headline["overrun_minutes"] == 27
    assert headline["overrun_bp"] == 386
    assert headline["mean_steps_per_sheet_x100"] == 700
    assert headline["mean_actual_minutes"] == 42
    assert headline["batches_by_status"] == {"planned": 4}
    assert headline["batches_without_sheet"] == ["batch-5"]
    assert headline["sheets_without_steps"] == []
    assert headline["makers"] == 2
    assert headline["styles"] == 2
    assert headline["vats_used"] == 2
    assert report["gaps"]["step_operator"] is None
    assert report["gaps"]["sheet_verified_on"] is None


def test_sequence_completeness_named(seeded: SeedStore) -> None:
    report = _make_scenario(seeded)
    sequence = report["sequence"]
    assert sequence["sheets_complete"] == 2
    assert sequence["complete_share_bp"] == 6667
    assert sequence["sheets_incomplete"] == ["sheet-3"]
    assert sequence["missing_by_step"]["fill"] == 0
    assert sequence["missing_by_step"]["brine"] == 1
    assert sequence["missing_by_step"]["cut"] == 1
    assert sequence["sheets_repeated_step"] == []
    assert sequence["sheets_out_of_order"] == ["sheet-3"]
    assert sequence["sheets_sequence_gap"] == []
    assert sequence["steps_per_sheet"]["total"] == 21
    assert sequence["steps_per_sheet"]["min"] == 3
    assert sequence["steps_per_sheet"]["max"] == 9
    assert sequence["canonical_steps"] == list(MAKE_STEPS)
    assert sequence["missing_by_step"]["mould"] == 1


def test_timing_detail_and_readings(seeded: SeedStore) -> None:
    report = _make_scenario(seeded)
    timing = report["timing"]
    assert timing["variance_minutes"]["count"] == 17
    assert timing["variance_minutes"]["total"] == 27
    assert timing["variance_minutes"]["mean"] == 1
    assert timing["variance_minutes"]["median"] == 0
    assert timing["variance_minutes"]["min"] == -10
    assert timing["variance_minutes"]["max"] == 15
    assert timing["steps_overrun"] == 8
    assert timing["steps_exact_plan"] == 4
    assert timing["steps_underrun"] == 5
    ranked = [row["step"] for row in timing["largest_overruns"]]
    assert ranked == ["s1-cook", "s1-rennet", "s1-press", "s1-fill", "s2-cook"]
    assert timing["largest_overruns"][0]["overrun_minutes"] == 15
    assert timing["done_without_plan"] == []
    assert timing["done_without_actual"] == []
    assert timing["skipped_step_names"] == {"cut": 1, "mould": 1, "rennet": 1}
    assert timing["pending_step_names"] == {"brine": 1}
    readings = report["readings"]
    assert readings["temperature_recorded"] == 12
    assert readings["temperature_coverage_bp"] == 5714
    assert readings["temperature_mdeg"]["mean"] == 27916
    assert readings["temperature_mdeg"]["min"] == 12000
    assert readings["temperature_mdeg"]["max"] == 38000
    assert readings["ph_recorded"] == 16
    assert readings["ph_coverage_bp"] == 7619
    assert readings["ph_milli"]["mean"] == 6168
    assert readings["ph_milli"]["min"] == 5200
    assert readings["ph_milli"]["max"] == 6700
    assert readings["temperature_mdeg"]["median"] == 30250
    without = readings["steps_without_readings"]
    assert without == ["s1-brine", "s1-drain", "s1-mould", "s2-cut", "s3-rennet"]


def test_previous_period_and_empty(seeded: SeedStore) -> None:
    report = _make_scenario(seeded)
    previous = report["previous_period"]
    assert previous["period"] == "2026-05"
    assert previous["batches"] == 1
    assert previous["batches_delta"] == 3
    assert previous["sheets"] == 1
    assert previous["steps"] == 2
    assert previous["steps_delta"] == 19
    assert previous["done_share_bp"] == 10000
    assert previous["overrun_bp"] == 2000
    assert previous["actual_minutes"] == 60
    assert previous["actual_delta_bp"] == 111166
    empty = make_process_report(seeded, "2026-01")
    assert empty["headline"]["batches"] == 0
    assert empty["headline"]["steps"] == 0
    assert empty["headline"]["done_share_bp"] is None
    assert empty["headline"]["overrun_bp"] is None
    assert empty["by_step"] == {}
    assert empty["sequence"]["sheets_complete"] == 0
    assert empty["previous_period"]["period"] == "2025-12"
    refuses_period(lambda: make_process_report(seeded, "June 2026"))


def test_make_analytics_cli(cli_admin: Cli) -> None:
    vats = cli_admin.group("vats")
    vats.add("cheese-vat", "vat-9", name="Vat 9", capacity_ml=4_000_000)
    vats.add(
        "vat-batch",
        "batch-9",
        vat="vat-9",
        cheese_style="cheddar",
        started_on="2026-06-03",
        milk_volume_ml=3_000_000,
    )
    result = vats.json("make-analytics", "2026-06")
    assert result["headline"]["batches"] == 1
    assert result["headline"]["batches_without_sheet"] == ["batch-9"]
    assert result["period"] == "2026-06"
