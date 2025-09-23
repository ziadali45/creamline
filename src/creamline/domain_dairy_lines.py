"""Dairy line rules: separation balance, packing caps, skim account.

A separator run reconciles exactly — cream plus skim plus sludge
equals input — and its fat figures must describe concentration,
not dilution. Packing runs draw down a churn or a yoghurt batch
cumulatively, waste included, so packed output can never exceed
what was made. Skim dispositions draw down the skim a run
produced the same way. Voided records release their drawdown;
every cap reads recorded rows only.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import grouped_by, period_rows, pick, sum_by
from creamline.units import date_of, ratio_bp


def split_recorded(rows: list[Record]) -> tuple[list[Record], int]:
    """Recorded rows and the voided count kept apart from them."""
    kept = [row for row in rows if row["status"] == "recorded"]
    return kept, len(rows) - len(kept)


def codes_where(rows: Iterable[Record], keep: Callable[[Record], bool]) -> list[str]:
    """Sorted codes of rows a report names for a missing piece."""
    return sorted(str(row["code"]) for row in rows if keep(row))


def fat_units(row: Mapping[str, object], volume: str, fat_bp: str) -> int:
    """Volume times fat basis points: fat mass up to one constant.

    Ratios of fat units need no density assumption, so recovery
    and skim loss read straight off the recorded volumes.
    """
    return int(str(row.get(volume) or 0)) * int(str(row.get(fat_bp) or 0))


def weighted_fat_bp(fat_units_total: int, volume_ml: int) -> int | None:
    """Volume-weighted fat bp from fat units, rounded half up; absent volume is None."""
    if not volume_ml:
        return None
    return (2 * fat_units_total + volume_ml) // (2 * volume_ml)


def packed_grams(row: Mapping[str, object]) -> int:
    """Butter grams one packing run put into packs, waste apart."""
    return int(str(row.get("packs") or 0)) * int(str(row.get("pack_size_grams") or 0))


def filled_ml(row: Mapping[str, object]) -> int:
    """Yoghurt millilitres one filling run put into pots, waste apart."""
    return int(str(row.get("pots") or 0)) * int(str(row.get("pot_ml") or 0))


def _drawn(
    store: Store,
    entity: str,
    filter_field: str,
    parent_code: str,
    amount: Callable[[Record], int],
) -> int:
    """Recorded drawdown against one parent record, void excluded."""
    return sum(
        amount(row)
        for row in store.all_records(
            entity, filters={filter_field: parent_code, "status": "recorded"}
        )
    )


def _separator_validate(store: Store, values: Record) -> None:
    input_ml = int(values.get("input_ml") or 0)
    parts = sum(int(values.get(name) or 0) for name in ("cream_ml", "skim_ml", "sludge_ml"))
    if parts != input_ml:
        raise conflict(
            "separator_balance",
            f"cream plus skim plus sludge is {parts}ml, input is {input_ml}ml; "
            "a separator run reconciles exactly",
        )
    fat_in = int(values.get("fat_in_bp") or 0)
    fat_cream = int(values.get("fat_cream_bp") or 0)
    fat_skim = int(values.get("fat_skim_bp") or 0)
    if fat_skim > fat_in:
        raise conflict(
            "separator_skim_fat",
            f"skim fat {fat_skim}bp exceeds incoming fat {fat_in}bp; "
            "the skim line is carrying cream or the sample is swapped",
        )
    if int(values.get("cream_ml") or 0) > 0 and fat_cream <= fat_in:
        raise conflict(
            "separator_cream_dilute",
            f"cream fat {fat_cream}bp does not exceed incoming fat {fat_in}bp; "
            "separation concentrates, check the bowl speed and feed rate",
        )


def fat_recovery_bp(run: Record) -> int | None:
    """Share of incoming fat captured in the cream, in basis points.

    Fat units are volume times fat basis points on both sides, so
    the ratio needs no density assumption. A zero-fat input has no
    recovery to report and returns None instead of a silent zero.
    """
    input_fat = fat_units(run, "input_ml", "fat_in_bp")
    if input_fat == 0:
        return None
    return ratio_bp(fat_units(run, "cream_ml", "fat_cream_bp"), input_fat)


def separator_efficiency(store: Store, run_code: str) -> dict[str, object]:
    run = store.get("separator_run", run_code)
    skim_sent = _drawn(
        store, "skim_disposition", "separator_run", run_code, lambda row: int(row["volume_ml"] or 0)
    )
    return {
        **pick(run, "code", "silo", "run_on", "status"),
        **pick(run, "input_ml", "cream_ml"),
        "cream_share_bp": ratio_bp(int(run["cream_ml"] or 0), int(run["input_ml"] or 1)),
        "fat_recovery_bp": fat_recovery_bp(run),
        "skim_ml": run["skim_ml"],
        "skim_dispatched_ml": skim_sent,
        "skim_remaining_ml": int(run["skim_ml"] or 0) - skim_sent,
        "sludge_ml": run["sludge_ml"],
    }


def _butter_packing_validate(store: Store, values: Record) -> None:
    churn = store.find("butter_churn", str(values.get("churn")))
    if churn is None:
        return
    require_status(churn, ("churned", "packed"), "churn_not_packable")
    this_run = packed_grams(values) + int(values.get("waste_grams") or 0)
    already = _drawn(
        store,
        "butter_packing_run",
        "churn",
        str(churn["code"]),
        lambda row: packed_grams(row) + int(row["waste_grams"] or 0),
    )
    butter = int(churn["butter_grams"] or 0)
    if already + this_run > butter:
        raise conflict(
            "packing_exceeds_churn",
            f"churn {churn['code']!r} holds {butter}g, {already}g already packed "
            f"or wasted, this run adds {this_run}g",
        )


def _yoghurt_packing_validate(store: Store, values: Record) -> None:
    batch = store.find("yoghurt_batch", str(values.get("batch")))
    if batch is None:
        return
    require_status(batch, ("set", "packed"), "yoghurt_not_packable")
    this_run = filled_ml(values) + int(values.get("waste_ml") or 0)
    already = _drawn(
        store,
        "yoghurt_packing_run",
        "batch",
        str(batch["code"]),
        lambda row: filled_ml(row) + int(row["waste_ml"] or 0),
    )
    milk = int(batch["milk_ml"] or 0)
    if already + this_run > milk:
        raise conflict(
            "packing_exceeds_batch",
            f"yoghurt batch {batch['code']!r} holds {milk}ml, {already}ml already "
            f"filled or wasted, this run adds {this_run}ml",
        )


def _skim_validate(store: Store, values: Record) -> None:
    run = store.find("separator_run", str(values.get("separator_run")))
    if run is None:
        return
    require_status(run, "recorded", "separator_run_void")
    already = _drawn(
        store,
        "skim_disposition",
        "separator_run",
        str(run["code"]),
        lambda row: int(row["volume_ml"] or 0),
    )
    volume = int(values.get("volume_ml") or 0)
    skim = int(run["skim_ml"] or 0)
    if already + volume > skim:
        raise conflict(
            "skim_over_dispatched",
            f"separator run {run['code']!r} produced {skim}ml skim, "
            f"{already}ml already dispatched, this adds {volume}ml",
        )
    dispatched = date_of(values.get("dispatched_on"))
    run_on = date_of(run["run_on"])
    if dispatched is not None and run_on is not None and dispatched < run_on:
        raise conflict(
            "skim_before_separation", f"skim dispatched {dispatched} before separator run {run_on}"
        )


def separation_report(store: Store, period: str) -> dict[str, object]:
    """Separator totals for one month with fat-weighted recovery."""
    runs = period_rows(store, "separator_run", "run_on", period, only_statuses=("recorded",))
    totals = {
        name: sum(int(row[name] or 0) for row in runs)
        for name in ("input_ml", "cream_ml", "skim_ml", "sludge_ml")
    }
    input_fat = sum(fat_units(row, "input_ml", "fat_in_bp") for row in runs)
    cream_fat = sum(fat_units(row, "cream_ml", "fat_cream_bp") for row in runs)
    run_codes = {str(row["code"]) for row in runs}
    by_disposition = sum_by(
        [
            row
            for row in store.all_records("skim_disposition", filters={"status": "recorded"})
            if str(row["separator_run"]) in run_codes
        ],
        "disposition",
        "volume_ml",
    )
    return {
        "period": period,
        "runs": len(runs),
        **totals,
        "cream_share_bp": ratio_bp(totals["cream_ml"], totals["input_ml"])
        if totals["input_ml"]
        else None,
        "fat_recovery_bp": ratio_bp(cream_fat, input_fat) if input_fat else None,
        "skim_by_disposition_ml": by_disposition,
        "skim_undispatched_ml": totals["skim_ml"] - sum(by_disposition.values()),
    }


def _packing_totals(
    store: Store, entity: str, parent_field: str, packed: Callable[[Record], int], waste_field: str
) -> dict[str, tuple[int, int]]:
    """Packed and waste totals per parent from one recorded scan."""
    recorded = store.all_records(entity, filters={"status": "recorded"})
    return {
        parent: (
            sum(packed(row) for row in rows),
            sum(int(row[waste_field] or 0) for row in rows),
        )
        for parent, rows in grouped_by(recorded, parent_field).items()
    }


def _remainder_rows(
    parents: list[Record],
    totals: dict[str, tuple[int, int]],
    keys: tuple[str, str, str, str, str],
) -> list[dict[str, object]]:
    """Remainder rows for open parents; the key names are the shape."""
    code_key, held_key, drawn_key, waste_key, remaining_key = keys
    rows: list[dict[str, object]] = []
    for parent in parents:
        drawn, waste = totals.get(str(parent["code"]), (0, 0))
        held = int(parent[held_key] or 0)
        rows.append(
            {
                code_key: parent["code"],
                held_key: held,
                drawn_key: drawn,
                waste_key: waste,
                remaining_key: held - drawn - waste,
            }
        )
    return rows


def packing_report(store: Store) -> dict[str, object]:
    """Unpacked remainder per churn and set yoghurt batch."""
    churns = _remainder_rows(
        [c for c in store.all_records("butter_churn") if c["status"] in ("churned", "packed")],
        _packing_totals(store, "butter_packing_run", "churn", packed_grams, "waste_grams"),
        ("churn", "butter_grams", "packed_grams", "waste_grams", "remaining_grams"),
    )
    batches = _remainder_rows(
        [b for b in store.all_records("yoghurt_batch") if b["status"] in ("set", "packed")],
        _packing_totals(store, "yoghurt_packing_run", "batch", filled_ml, "waste_ml"),
        ("batch", "milk_ml", "filled_ml", "waste_ml", "remaining_ml"),
    )
    return {
        "churns": churns,
        "yoghurt_batches": batches,
        "butter_remaining_grams": sum(int(str(row["remaining_grams"])) for row in churns),
        "yoghurt_remaining_ml": sum(int(str(row["remaining_ml"])) for row in batches),
    }


register("separator_run", validate_create=_separator_validate)
register("butter_packing_run", validate_create=_butter_packing_validate)
register("yoghurt_packing_run", validate_create=_yoghurt_packing_validate)
register("skim_disposition", validate_create=_skim_validate)
