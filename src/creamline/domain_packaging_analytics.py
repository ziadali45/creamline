"""Packaging economics: run-to-lot conversion, labels, pallets.

Runs packed in the period are the cohort (abandoned apart);
lots, label batches and pallets join through their run or lot
whenever they were recorded, while reprints and pallet
movements are period activity and may patch earlier cohorts --
the two bases are labelled, never blended. Lot value is units
x unit_price_cents: gross lot value at list price, not revenue,
since a shipped lot is not a sale record.

Gaps stated, not smoothed over: no packaging run carries
material or labour cost, so cost per unit and margin are None
rather than price minus an invented cost. A run may name a
wheel, a cut, both or neither; source conversion is computed
only where the link exists and the unlinked are counted, so a
missing link never reads as zero yield. Pallet coverage counts
stored pallets (the validator's basis); shipped pallets are
counted apart. Expired and recalled lots are the write-off,
valued at list price like every other lot figure.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_packaging import LABEL_SPOILAGE_BP
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sum_by,
)
from creamline.units import period_bounds

_BASIS = {
    "cohort": "packaging runs packed in period; lots/labels/pallets join by run or lot",
    "period_activity": "reprints and pallet movements dated in period, any cohort",
    "lot_value": "units x unit_price_cents at list price; gross value, not revenue",
    "cost_and_margin": "no material or labour cost field on a run; both None",
    "pallet_coverage": "stored pallets over lot units; shipped counted apart",
}


def _units(rows: list[Record]) -> int:
    return sum(int(row["units"] or 0) for row in rows)


def _grams(rows: list[Record]) -> int:
    return sum(int(row["units"] or 0) * int(row["unit_weight_grams"] or 0) for row in rows)


def _value(rows: list[Record]) -> int:
    return sum(int(row["units"] or 0) * int(row["unit_price_cents"] or 0) for row in rows)


def _allowance(units: int) -> int:
    return units + -(-units * LABEL_SPOILAGE_BP // 10000)


def _product_cells(runs: list[Record]) -> dict[str, dict[str, object]]:
    total_units = _units(runs)
    return {
        product: {
            "runs": len(rows),
            "units": _units(rows),
            "packed_grams": _grams(rows),
            "unit_share_bp": ratio_bp_or_none(_units(rows), total_units),
            "mean_unit_weight_grams": _grams(rows) // _units(rows) if _units(rows) else None,
        }
        for product, rows in sorted(grouped_by(runs, "product_name").items())
    }


def _source(store: Store, runs: list[Record]) -> dict[str, object]:
    wheels = records_by_code(store, "cheese_wheel")
    cuts = records_by_code(store, "wheel_cut")
    wheel_runs = [row for row in runs if row["wheel"]]
    cut_runs = [row for row in runs if row["cut"]]
    wheel_grams = sum(int(wheels[str(row["wheel"])]["weight_grams"] or 0) for row in wheel_runs)
    cut_saleable = sum(int(cuts[str(row["cut"])]["total_grams"] or 0) for row in cut_runs)
    cut_waste = sum(int(cuts[str(row["cut"])]["waste_grams"] or 0) for row in cut_runs)
    return {
        "with_wheel": len(wheel_runs),
        "with_cut": len(cut_runs),
        "with_both": sum(1 for row in runs if row["wheel"] and row["cut"]),
        "with_neither": sum(1 for row in runs if not row["wheel"] and not row["cut"]),
        "wheel_packed_grams": _grams(wheel_runs),
        "wheel_weight_grams": wheel_grams,
        "wheel_conversion_bp": ratio_bp_or_none(_grams(wheel_runs), wheel_grams),
        "over_packed_wheel_runs": sorted(
            str(row["code"])
            for row in wheel_runs
            if _grams([row]) > int(wheels[str(row["wheel"])]["weight_grams"] or 0)
        ),
        "cut_packed_grams": _grams(cut_runs),
        "cut_saleable_grams": cut_saleable,
        "cut_conversion_bp": ratio_bp_or_none(_grams(cut_runs), cut_saleable),
        "cut_waste_grams": cut_waste,
        "cut_waste_bp_of_gross": ratio_bp_or_none(cut_waste, cut_saleable + cut_waste),
    }


def _lots(runs: list[Record], lots: list[Record], period: str) -> dict[str, object]:
    by_run = grouped_by(lots, "run")
    by_status = grouped_by(lots, "status")
    writeoff = [row for row in lots if row["status"] in ("expired", "recalled")]
    expiring = [
        row
        for row in lots
        if str(row["expires_on"]).startswith(period) and row["status"] in ("available", "reserved")
    ]
    return {
        "count": len(lots),
        "units": _units(lots),
        "conversion_bp": ratio_bp_or_none(_units(lots), _units(runs)),
        "un_lotted_units": _units(runs) - _units(lots),
        "over_lotted_runs": sorted(
            str(run["code"])
            for run in runs
            if _units(by_run.get(str(run["code"]), [])) > int(run["units"] or 0)
        ),
        "runs_without_lots": sorted(
            str(run["code"]) for run in runs if str(run["code"]) not in by_run
        ),
        "lot_grams": _grams(lots),
        "value_cents": _value(lots),
        "value_per_kg_cents": _value(lots) * 1000 // _grams(lots) if _grams(lots) else None,
        "unit_price_cents": distribution([int(row["unit_price_cents"] or 0) for row in lots]),
        "by_status": {
            status: {"lots": len(rows), "units": _units(rows), "value_cents": _value(rows)}
            for status, rows in sorted(by_status.items())
        },
        "by_channel": {
            channel: {
                "lots": len(rows),
                "units": _units(rows),
                "value_cents": _value(rows),
                "mean_unit_price_cents": _value(rows) // _units(rows) if _units(rows) else None,
            }
            for channel, rows in sorted(grouped_by(lots, "channel").items())
        },
        "writeoff_units": _units(writeoff),
        "writeoff_value_cents": _value(writeoff),
        "writeoff_share_bp": ratio_bp_or_none(_units(writeoff), _units(lots)),
        "expiring_in_period_units": _units(expiring),
        "expiring_in_period_value_cents": _value(expiring),
        "cost_per_unit_cents": None,
        "margin_cents": None,
    }


def _labels(
    store: Store, period: str, runs: list[Record], batches: list[Record]
) -> dict[str, object]:
    by_run = grouped_by(batches, "run")
    labels = sum(int(row["label_count"] or 0) for row in batches)
    allowance = sum(_allowance(int(run["units"] or 0)) for run in runs)
    reprints = period_rows(
        store, "label_reprint", "reprinted_on", period, only_statuses=("recorded",)
    )
    return {
        "batches": len(batches),
        "labels": labels,
        "labels_per_unit_bp": ratio_bp_or_none(labels, _units(runs)),
        "spoilage_allowance_labels": allowance,
        "allowance_headroom_labels": allowance - labels,
        "over_allowance_runs": sorted(
            str(run["code"])
            for run in runs
            if sum(int(row["label_count"] or 0) for row in by_run.get(str(run["code"]), []))
            > _allowance(int(run["units"] or 0))
        ),
        "runs_without_labels": sorted(
            str(run["code"]) for run in runs if str(run["code"]) not in by_run
        ),
        "by_template": {
            template: len(rows)
            for template, rows in sorted(
                grouped_by(batches, lambda row: str(row["template"] or "(unstated)")).items()
            )
        },
        "reprints_in_period": len(reprints),
        "reprinted_units_in_period": _units(reprints),
        "reprint_bp_of_cohort_labels": ratio_bp_or_none(_units(reprints), labels),
        "reprints_by_reason": dict(sorted(sum_by(reprints, "reason", "units").items())),
        "reprint_batches_touched": len({str(row["label_batch"]) for row in reprints}),
    }


def _pallets(
    store: Store, period: str, lots: list[Record], pallets: list[Record]
) -> dict[str, object]:
    stored = [row for row in pallets if row["status"] == "stored"]
    by_lot = grouped_by(stored, "lot")
    movements = period_rows(
        store, "pallet_movement", "moved_on", period, only_statuses=("recorded",)
    )
    return {
        "stored_pallets": len(stored),
        "stored_units": _units(stored),
        "palletised_bp": ratio_bp_or_none(_units(stored), _units(lots)),
        "unpalletised_units": _units(lots) - _units(stored),
        "shipped_pallets": sum(1 for row in pallets if row["status"] == "shipped"),
        "mean_units_per_stored_pallet": _units(stored) // len(stored) if stored else None,
        "by_location": {
            location: {"pallets": len(rows), "units": _units(rows)}
            for location, rows in sorted(grouped_by(stored, "location").items())
        },
        "lots_without_stored_pallets": sorted(
            str(lot["code"]) for lot in lots if str(lot["code"]) not in by_lot
        ),
        "movements_in_period": len(movements),
        "pallets_moved_in_period": len({str(row["pallet"]) for row in movements}),
        "movements_by_destination": dict(sorted(count_by(movements, "to_location").items())),
    }


def packaging_economics_report(store: Store, period: str) -> dict[str, object]:
    """Run-to-lot conversion, lot value, label spoilage, pallets."""
    period_bounds(period)
    dated = period_rows(store, "packaging_run", "packed_on", period)
    runs = [row for row in dated if row["status"] != "abandoned"]
    run_codes = {str(run["code"]) for run in runs}
    lots = [row for row in store.all_records("finished_lot") if str(row["run"]) in run_codes]
    lot_codes = {str(lot["code"]) for lot in lots}
    batches = [row for row in store.all_records("label_batch") if str(row["run"]) in run_codes]
    pallets = [row for row in store.all_records("pallet") if str(row["lot"]) in lot_codes]
    return period_report(
        period,
        basis=_BASIS,
        runs={
            "count": len(runs),
            "abandoned": len(dated) - len(runs),
            "by_status": dict(sorted(count_by(runs, "status").items())),
            "units": _units(runs),
            "packed_grams": _grams(runs),
            "mean_unit_weight_grams": _grams(runs) // _units(runs) if _units(runs) else None,
            "shelf_life_days": distribution([int(row["shelf_life_days"] or 0) for row in runs]),
            "unit_weighted_shelf_life_days": (
                sum(int(row["units"] or 0) * int(row["shelf_life_days"] or 0) for row in runs)
                // _units(runs)
                if _units(runs)
                else None
            ),
            "by_product": _product_cells(runs),
        },
        source=_source(store, runs),
        lots=_lots(runs, lots, period),
        labels=_labels(store, period, runs, batches),
        pallets=_pallets(store, period, lots, pallets),
    )
