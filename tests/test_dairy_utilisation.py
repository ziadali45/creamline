"""Dairy line utilisation: packing drawdown, skim account, whey."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses_period
from test_dairy import seed_cream, seed_whey, seed_whey_contract, seed_yoghurt
from test_dairy_lines import (
    seed_butter_packing,
    seed_churn,
    seed_separator,
    seed_set_yoghurt,
    seed_skim,
    seed_yoghurt_packing,
)
from test_storage import seed_silo
from test_vats import seed_vat_batch

from creamline.domain_dairy_utilisation import line_utilisation_report

_BUTTER_FIELDS = "code churn packed_on pack_size_grams packs waste_grams line"
_BUTTER_PACKS = [
    ("pack-1", "churn-1", "2026-06-07", 250, 200, 1000, "line-a"),
    ("pack-2", "churn-1", "2026-06-08", 250, 12, 0, None),
    ("pack-3", "churn-2", "2026-06-12", 500, 20, 500, "line-a"),
    ("pack-void", "churn-2", "2026-06-13", 500, 2, 0, "line-b"),
]
_YOG_FIELDS = "code batch packed_on pot_ml pots waste_ml flavour"
_YOG_PACKS = [
    ("fill-1", "yog-1", "2026-06-06", 500, 900, 10_000, "fruit"),
    ("fill-2", "yog-1", "2026-06-07", 500, 80, 0, "plain"),
    ("fill-3", "yog-2", "2026-06-11", 250, 400, 5_000, "honey"),
    ("fill-void", "yog-2", "2026-06-12", 250, 10, 0, "vanilla"),
]
_SKIM_FIELDS = "code separator_run disposition volume_ml dispatched_on destination"
_SKIMS = [
    ("skim-1", "sep-1", "cottage_cheese", 800_000, "2026-06-06", "Creamery"),
    ("skim-2", "sep-1", "powder", 75_000, "2026-06-20", None),
    ("skim-3", "sep-2", "animal_feed", 125_000, "2026-06-25", "Farm"),
    ("skim-void", "sep-2", "disposal", 10_000, "2026-06-26", "Drain"),
]
_WHEY_FIELDS = "code collected_on volume_ml protein_bp disposition"
_WHEYS = [
    ("whey-1", "2026-06-02", 3_500_000, 80, "animal_feed"),
    ("whey-2", "2026-06-09", 500_000, 120, "ricotta"),
    ("whey-3", "2026-06-15", 100_000, None, "disposal"),
    ("whey-4", "2026-06-18", 200_000, 60, "fertiliser"),
]

_CREAM_TABLE_FIELDS = "code separated_on input_ml cream_ml skim_ml fat_bp"
_CREAMS = [
    ("cream-2", "2026-06-10", 480_000, 57_600, 422_400, 3550),
    ("cream-3", "2026-06-15", 300_000, 36_000, 264_000, 3800),
]
_CHURN_FIELDS = "code cream_batch churned_on butter_grams salt_bp"
_CHURNS = [
    ("churn-2", "cream-2", "2026-06-11", 20_000, 80),
    ("churn-3", "cream-3", "2026-06-16", 10_000, 90),
]
_YOG_BATCH_FIELDS = "code cultured_on milk_ml final_ph_milli"
_YOG_BATCHES = [("yog-2", "2026-06-10", 300_000, 4450), ("yog-3", "2026-06-20", 200_000, 4500)]
_SEP_FIELDS = "code run_on input_ml cream_ml skim_ml sludge_ml fat_in_bp fat_cream_bp fat_skim_bp"
_SEPARATORS = [
    ("sep-2", "2026-06-10", 600_000, 72_000, 525_000, 3_000, 410, 3300, 7),
    ("sep-3", "2026-06-28", 400_000, 44_000, 354_000, 2_000, 390, 3200, 5),
]
_CONTRACT_FIELDS = "code buyer price_cents_per_1000l starts_on ends_on min_monthly_ml"
_CONTRACTS = [
    ("whey-2026", "Pig Farm Co", 2500, "2026-01-01", "2026-12-31", 4_000_000),
    ("whey-short", "Goat Co", 1800, "2026-06-01", "2026-07-20", 500_000),
    ("whey-draft", "Later Ltd", 2000, "2026-08-01", "2026-12-31", 0),
]


def _maker(entity: str) -> object:
    return lambda seeded, code, **values: seeded.make(entity, code, **values)


def _rows(seeded: SeedStore, seed: object, fields: str, table: list[tuple[object, ...]]) -> None:
    for row in table:
        values = dict(zip(fields.split(), row, strict=True))
        seed(seeded, str(values.pop("code")), **values)  # type: ignore[operator]


def _dairy_utilisation_scenario(seeded: SeedStore) -> dict[str, object]:
    seed_silo(seeded)
    seed_churn(seeded)  # cream-1 -> churn-1, 54kg butter
    _rows(seeded, seed_cream, _CREAM_TABLE_FIELDS, _CREAMS)
    _rows(seeded, _maker("butter_churn"), _CHURN_FIELDS, _CHURNS)
    _rows(seeded, seed_butter_packing, _BUTTER_FIELDS, _BUTTER_PACKS)
    seeded.move("butter_packing_run", "pack-void", "void")
    seed_set_yoghurt(seeded)  # yog-1, 500l, set
    _rows(seeded, seed_yoghurt, _YOG_BATCH_FIELDS, _YOG_BATCHES)
    for code in ("yog-2", "yog-3"):
        seeded.move("yoghurt_batch", code, "set")
    _rows(seeded, seed_yoghurt_packing, _YOG_FIELDS, _YOG_PACKS)
    seeded.move("yoghurt_packing_run", "fill-void", "void")
    seed_separator(seeded)  # sep-1 Jun5, skim 875l
    _rows(seeded, seed_separator, _SEP_FIELDS, _SEPARATORS)
    _rows(seeded, seed_skim, _SKIM_FIELDS, _SKIMS)
    seeded.move("skim_disposition", "skim-void", "void")
    seed_vat_batch(seeded)
    _rows(seeded, seed_whey, _WHEY_FIELDS, _WHEYS)
    seeded.move("whey_batch", "whey-1", "used")
    seeded.move("whey_batch", "whey-3", "disposed")
    _rows(seeded, seed_whey_contract, _CONTRACT_FIELDS, _CONTRACTS)
    for code in ("whey-2026", "whey-short"):
        seeded.move("whey_contract", code, "active")
    return line_utilisation_report(seeded, "2026-06")


def test_packing_drawdown_cohorts(seeded: SeedStore) -> None:
    result = _dairy_utilisation_scenario(seeded)
    butter, yog = result["butter_packing"], result["yoghurt_packing"]  # type: ignore[assignment]
    assert (butter["runs"], butter["voided"], butter["active_days"], butter["packs"]) == (
        3,
        1,
        3,
        232,
    )
    assert (butter["packed_total"], butter["waste_total"], butter["waste_bp_of_drawn"]) == (
        63_000,
        1_500,
        233,
    )
    assert butter["packs_per_run"]["median"] == 20  # type: ignore[index]
    assert butter["by_pack_size_grams"] == [
        {"key": "250", "rows": 2, "volume": 53_000, "share_bp": 8413},
        {"key": "500", "rows": 1, "volume": 10_000, "share_bp": 1587},
    ]
    assert butter["by_line"][0] == {"key": "line-a", "rows": 2, "volume": 60_000, "share_bp": 9524}
    assert butter["line_unstated_runs"] == 1
    cohort = butter["churn_cohort"]
    assert (cohort["parents"], cohort["held_total"], cohort["drawn_total"]) == (3, 84_000, 64_500)
    assert (cohort["remaining_total"], cohort["utilisation_weighted_bp"]) == (19_500, 7679)
    assert cohort["utilisation_bp_distribution"] == {
        "count": 3,
        "total": 15_250,
        "mean": 5083,
        "median": 5250,
        "min": 0,
        "max": 10_000,
    }
    assert (cohort["fully_drawn"], cohort["partially_drawn"], cohort["untouched"]) == (
        1,
        1,
        ["churn-3"],
    )
    assert cohort["remaining_distribution"]["mean"] == 9_750  # type: ignore[index]
    assert (yog["runs"], yog["voided"], yog["pots"], yog["packed_total"]) == (3, 1, 1380, 590_000)
    assert (yog["waste_total"], yog["waste_bp_of_drawn"]) == (15_000, 248)
    assert [cell["key"] for cell in yog["by_flavour"]] == ["fruit", "honey", "plain"]
    assert yog["by_flavour"][0]["share_bp"] == 7627  # type: ignore[index]
    assert yog["by_pot_ml"][0] == {"key": "500", "rows": 2, "volume": 490_000, "share_bp": 8305}
    batch = yog["batch_cohort"]
    assert (batch["held_total"], batch["drawn_total"], batch["remaining_total"]) == (
        1_000_000,
        605_000,
        395_000,
    )
    assert batch["utilisation_weighted_bp"] == 6050
    assert batch["utilisation_bp_distribution"]["median"] == 3500  # type: ignore[index]
    assert (batch["fully_drawn"], batch["untouched"]) == (1, ["yog-3"])
    assert result["line_capacity_utilisation_bp"] is None


def test_skim_account_and_whey_disposition(seeded: SeedStore) -> None:
    result = _dairy_utilisation_scenario(seeded)
    skim, whey = result["skim"], result["whey"]  # type: ignore[assignment]
    assert (skim["dispatched_rows"], skim["voided"], skim["dispatched_ml"]) == (3, 1, 1_000_000)
    assert skim["by_disposition"] == [
        {"key": "cottage_cheese", "rows": 1, "volume": 800_000, "share_bp": 8000},
        {"key": "animal_feed", "rows": 1, "volume": 125_000, "share_bp": 1250},
        {"key": "powder", "rows": 1, "volume": 75_000, "share_bp": 750},
    ]
    assert skim["disposal_share_bp"] == 0
    assert skim["dispatch_lag_days"] == {
        "count": 3,
        "total": 31,
        "mean": 10,
        "median": 15,
        "min": 1,
        "max": 15,
    }
    assert skim["separator_runs_touched"] == 2
    assert (skim["destination_missing_rows"], skim["destination_missing_ml"]) == (1, 75_000)
    cohort = skim["run_cohort"]
    assert (cohort["held_total"], cohort["drawn_total"], cohort["remaining_total"]) == (
        1_754_000,
        1_000_000,
        754_000,
    )
    assert cohort["utilisation_weighted_bp"] == 5701
    assert cohort["utilisation_bp_distribution"]["median"] == 2381  # type: ignore[index]
    assert (cohort["fully_drawn"], cohort["untouched"]) == (1, ["sep-3"])
    assert skim["oldest_undispatched"] == {
        "code": "sep-2",
        "run_on": "2026-06-10",
        "remaining_ml": 400_000,
        "age_days": 20,
    }
    assert result["skim_value_cents"] is None
    assert (whey["batches"], whey["volume_ml"]) == (4, 4_300_000)
    assert [cell["key"] for cell in whey["by_disposition"]] == [
        "animal_feed",
        "ricotta",
        "fertiliser",
        "disposal",
    ]
    assert whey["by_disposition"][0]["share_bp"] == 8140  # type: ignore[index]
    assert whey["by_status_ml"] == {"collected": 700_000, "disposed": 100_000, "used": 3_500_000}
    assert (whey["used_share_bp"], whey["disposed_share_bp"], whey["still_collected_ml"]) == (
        8140,
        233,
        700_000,
    )
    assert whey["protein_stated_volume_share_bp"] == 9767
    assert whey["protein_grams"] == 35_200
    assert whey["protein_missing"] == ["whey-3"]
    assert whey["active_contracts_overlapping"] == 2
    assert whey["contract_buyers"] == ["Goat Co", "Pig Farm Co"]
    assert whey["contract_minimum_ml_total"] == 4_500_000
    assert whey["contracts_expiring_within_30d"] == ["whey-short"]
    assert whey["draft_contracts"] == 1


def test_empty_period_and_invalid_period(seeded: SeedStore) -> None:
    empty = line_utilisation_report(seeded, "2026-06")
    assert empty["butter_packing"]["runs"] == 0  # type: ignore[index]
    assert empty["skim"]["oldest_undispatched"] is None  # type: ignore[index]
    assert empty["whey"]["used_share_bp"] is None  # type: ignore[index]
    refuses_period(lambda: line_utilisation_report(seeded, "June"))


def test_utilisation_cli_empty(cli_admin: Cli) -> None:
    report = cli_admin.group("dairy").json("line-utilisation", "2026-06")
    assert report["skim"]["dispatched_ml"] == 0
    assert report["whey"]["batches"] == 0
