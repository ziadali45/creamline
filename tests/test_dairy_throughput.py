"""Dairy line throughput: fat closure, calendar use, cohort funnels."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses
from test_dairy import seed_cream, seed_yoghurt
from test_dairy_lines import seed_separator
from test_storage import seed_silo

from creamline.domain_dairy_throughput import line_throughput_report

_SEP_FIELDS = (
    "code run_on silo input_ml cream_ml skim_ml sludge_ml fat_in_bp fat_cream_bp fat_skim_bp"
)
_SEPARATORS = [
    ("sep-a", "2026-06-05", "silo-1", 1_000_000, 120_000, 875_000, 5_000, 400, 3200, 5),
    ("sep-b", "2026-06-05", "silo-1", 500_000, 50_000, 447_500, 2_500, 360, 3000, 4),
    ("sep-c", "2026-06-20", "silo-2", 800_000, 88_000, 708_000, 4_000, 420, 3400, 6),
    ("sep-void", "2026-06-21", "silo-1", 100_000, 10_000, 89_500, 500, 400, 3200, 5),
    ("sep-may", "2026-05-10", "silo-1", 1_000_000, 110_000, 885_000, 5_000, 400, 3200, 5),
]
_CREAM_FIELDS = "code separated_on input_ml cream_ml skim_ml fat_bp"
_CREAMS = [
    ("cream-1", "2026-06-05", 1_000_000, 120_000, 880_000, 4000),
    ("cream-2", "2026-06-10", 500_000, 60_000, 440_000, 3600),
    ("cream-3", "2026-06-12", 400_000, 44_000, 356_000, None),
    ("cream-4", "2026-06-15", 300_000, 33_000, 267_000, 3800),
    ("cream-5", "2026-06-18", 250_000, 30_000, 220_000, 3400),
    ("cream-6", "2026-06-22", 200_000, 24_000, 176_000, 3700),
    ("cream-old", "2026-05-20", 200_000, 22_000, 178_000, 3900),
]
_CHURN_FIELDS = "code cream_batch churned_on butter_grams buttermilk_ml salt_bp"
_CHURNS = [
    ("churn-1", "cream-1", "2026-06-06", 54_000, 30_000, 150),
    ("churn-2", "cream-2", "2026-06-10", 15_300, 9_000, 0),
    ("churn-3", "cream-5", "2026-06-19", 8_000, 5_000, 100),
    ("churn-4", "cream-6", "2026-06-23", 7_000, 4_000, 120),
]
_YOG_FIELDS = "code cultured_on milk_ml incubation_minutes incubation_mdeg final_ph_milli culture"
_YOGHURTS = [
    ("yog-1", "2026-06-05", 500_000, 360, 43_000, 4500, "cult-1"),
    ("yog-2", "2026-06-08", 300_000, 0, None, 4100, None),
    ("yog-3", "2026-06-25", 200_000, 420, 44_000, 4800, "cult-1"),
    ("yog-4", "2026-06-12", 400_000, 300, 42_500, 4400, None),
    ("yog-5", "2026-06-28", 100_000, 0, None, None, None),
]


def _scenario(seeded: SeedStore) -> dict[str, object]:
    seed_silo(seeded)
    seed_silo(seeded, "silo-2", capacity=6_000_000)
    seeded.make(
        "starter_culture",
        "cult-1",
        name="Mesophilic",
        received_on="2026-06-01",
        expires_on="2026-09-01",
        doses=40,
    )
    for row in _SEPARATORS:
        values = dict(zip(_SEP_FIELDS.split(), row, strict=True))
        seed_separator(seeded, str(values.pop("code")), **values)
    seeded.move("separator_run", "sep-void", "void")
    for row in _CREAMS:
        values = dict(zip(_CREAM_FIELDS.split(), row, strict=True))
        seed_cream(seeded, str(values.pop("code")), **values)
    for row in _CHURNS:
        values = dict(zip(_CHURN_FIELDS.split(), row, strict=True))
        seeded.make("butter_churn", str(values.pop("code")), **values)
    # Fat cleared after churning: churn-3 recovery becomes unjudged.
    seeded.update("cream_batch", "cream-5", fat_bp=None, actor="mia")
    seeded.move("cream_batch", "cream-4", "discarded")
    seeded.move("butter_churn", "churn-4", "discarded")
    for row in _YOGHURTS:
        values = dict(zip(_YOG_FIELDS.split(), row, strict=True))
        seed_yoghurt(seeded, str(values.pop("code")), **values)
    seeded.move("yoghurt_batch", "yog-1", "set")
    seeded.move("yoghurt_batch", "yog-2", "discarded")
    seeded.move("yoghurt_batch", "yog-4", "set")
    seeded.move("yoghurt_batch", "yog-4", "packed")
    return line_throughput_report(seeded, "2026-06")


def test_separator_throughput_and_fat_closure(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    sep = report["separator"]  # type: ignore[assignment]
    assert (sep["runs"], sep["voided"], sep["calendar_days"], sep["active_days"]) == (3, 1, 30, 2)
    assert (sep["active_day_share_bp"], sep["runs_per_active_day_x100"]) == (667, 150)
    assert (sep["input_ml"], sep["cream_ml"], sep["skim_ml"], sep["sludge_ml"]) == (
        2_300_000,
        258_000,
        2_030_500,
        11_500,
    )
    assert sep["input_per_active_day_ml"] == 1_150_000
    assert sep["daily_input_ml"] == {
        "count": 2,
        "total": 2_300_000,
        "mean": 1_150_000,
        "median": 1_150_000,
        "min": 800_000,
        "max": 1_500_000,
    }
    assert (sep["cream_share_bp"], sep["skim_share_bp"], sep["sludge_share_bp"]) == (
        1122,
        8828,
        50,
    )
    # Fat units: in 916M, cream 833.2M, skim 10.413M.
    assert (sep["input_fat_bp"], sep["cream_fat_bp"], sep["skim_fat_bp"]) == (398, 3229, 5)
    assert (sep["fat_recovery_bp"], sep["skim_fat_loss_bp"], sep["fat_closure_bp"]) == (
        9096,
        114,
        9210,
    )
    assert sep["unaccounted_fat_units"] == 72_387_000
    assert sep["fat_overclosed_runs"] == []
    assert sep["recovery_bp_distribution"] == {
        "count": 3,
        "total": 26_838,
        "mean": 8946,
        "median": 8905,
        "min": 8333,
        "max": 9600,
    }
    assert (sep["zero_fat_runs"], sep["recovery_below_9000bp"]) == (0, ["sep-b", "sep-c"])
    assert sep["concentration_bp"]["median"] == 80_952  # type: ignore[index]
    assert sep["by_silo"] == [
        {
            "silo": "silo-1",
            "runs": 2,
            "active_days": 1,
            "input_ml": 1_500_000,
            "cream_share_bp": 1133,
            "fat_recovery_bp": 9207,
            "sludge_share_bp": 50,
        },
        {
            "silo": "silo-2",
            "runs": 1,
            "active_days": 1,
            "input_ml": 800_000,
            "cream_share_bp": 1100,
            "fat_recovery_bp": 8905,
            "sludge_share_bp": 50,
        },
    ]
    assert sep["previous_period"] == {
        "period": "2026-05",
        "runs": 1,
        "input_ml": 1_000_000,
        "input_delta_bp": 13_000,
        "fat_recovery_bp": 8800,
        "recovery_delta_bp": 296,
    }
    assert report["hourly_throughput_ml"] is None
    assert report["capacity_utilisation_bp"] is None


def test_cream_churn_and_yoghurt_cohorts(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    cream, churn, yog = report["cream"], report["churn"], report["yoghurt"]  # type: ignore[assignment]
    assert (cream["batches"], cream["by_status"]) == (
        6,
        {"churned": 4, "discarded": 1, "separated": 1},
    )
    assert (cream["input_ml"], cream["cream_ml"], cream["cream_share_bp"]) == (
        2_650_000,
        311_000,
        1174,
    )
    assert cream["fat_bp_distribution"]["mean"] == 3775  # type: ignore[index]
    assert cream["fat_missing"] == ["cream-3", "cream-5"]
    assert cream["fat_stated_cream_share_bp"] == 7621
    assert (cream["churned_share_bp"], cream["discarded_share_bp"]) == (6667, 1667)
    assert cream["separated_to_churned_days"]["median"] == 1  # type: ignore[index]
    assert (cream["same_day_churns"], cream["churned_before_separated"]) == (1, [])
    assert cream["still_separated_register"] == 2
    assert cream["oldest_still_separated"] == [
        {"code": "cream-old", "age_days": 41},
        {"code": "cream-3", "age_days": 18},
    ]
    assert (churn["churns"], churn["discarded"], churn["discarded_butter_grams"]) == (3, 1, 7_000)
    assert (churn["butter_grams"], churn["buttermilk_ml"]) == (77_300, 44_000)
    assert churn["buttermilk_ml_per_kg_butter"] == 569
    assert churn["salt_bp_distribution"]["median"] == 100  # type: ignore[index]
    assert churn["salted_share_bp"] == 6667
    # Judged ceilings 60kg + 27kg; churn-3 cream states no fat.
    assert churn["recovery_bp_distribution"] == {
        "count": 2,
        "total": 14_667,
        "mean": 7333,
        "median": 7333,
        "min": 5667,
        "max": 9000,
    }
    assert churn["recovery_weighted_bp"] == 7966
    assert churn["butter_grams_per_1000l_cream"] == 385_000
    assert churn["unjudged"] == ["churn-3"]
    assert (yog["batches"], yog["milk_ml"], yog["set_rate_bp"]) == (5, 1_500_000, 6667)
    assert yog["by_status"] == {"discarded": 1, "incubating": 2, "packed": 1, "set": 1}
    assert yog["discarded_share_bp"] == 2000
    assert yog["incubating"] == [
        {"code": "yog-3", "age_days": 5},
        {"code": "yog-5", "age_days": 2},
    ]
    assert yog["final_ph_milli_distribution"]["mean"] == 4450  # type: ignore[index]
    assert (yog["ph_in_band_bp"], yog["ph_below_band"], yog["ph_above_band"]) == (5000, 1, 1)
    assert yog["ph_missing"] == ["yog-5"]
    assert yog["incubation_minutes_distribution"]["mean"] == 360  # type: ignore[index]
    assert (yog["incubation_minutes_unstated"], yog["incubation_mdeg_missing"]) == (2, 2)
    assert yog["incubation_mdeg_distribution"]["median"] == 43_000  # type: ignore[index]
    assert yog["culture_coverage_bp"] == 4000
    assert yog["without_culture"] == ["yog-2", "yog-4", "yog-5"]
    assert yog["milk_by_culture_ml"] == {"cult-1": 700_000, "unstated": 800_000}


def test_empty_period_and_invalid_period(seeded: SeedStore) -> None:
    empty = line_throughput_report(seeded, "2026-06")
    sep = empty["separator"]  # type: ignore[assignment]
    assert (sep["runs"], sep["active_days"], sep["fat_recovery_bp"]) == (0, 0, None)
    assert sep["runs_per_active_day_x100"] is None
    assert empty["yoghurt"]["set_rate_bp"] is None  # type: ignore[index]
    with refuses("invalid_period"):
        line_throughput_report(seeded, "2026-13")


def test_throughput_cli_empty(cli_admin: Cli) -> None:
    report = cli_admin.group("dairy").json("line-throughput", "2026-06")
    assert report["separator"]["runs"] == 0
    assert report["capacity_utilisation_bp"] is None
