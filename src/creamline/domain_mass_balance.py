"""Mass balance and fat recovery over intake, vats, curd, and whey.

Read-only reports joining one batched scan per entity in memory.
Basis stated once: 1 ml of milk or whey counts as 1 g (the same
convention ``batch_yield`` uses for actual yield bp), solids are
``apply_bp`` per record rounded half up then summed, and yield
variance is actual minus expected in basis points, not relative.
"""

from __future__ import annotations

from datetime import timedelta

from creamline.declarations import Record
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    grouped_by,
    latest_by,
    period_rows,
    sum_by,
    total_of,
)
from creamline.units import (
    apply_bp,
    period_bounds,
    ratio_bp,
    required_int_field,
    weighted_average_bp,
)

_MASS_BALANCE_BASIS = "1 ml counted as 1 g; solids apply_bp per record, half up, then summed"


def _solids(rows: list[Record], volume: str, component_bp: str) -> int:
    return sum(
        apply_bp(required_int_field(row, volume), required_int_field(row, component_bp))
        for row in rows
    )


def _bp(part: int, whole: int) -> int:
    return ratio_bp(part, whole) if whole else 0


def _weighted_bp(rows: list[Record], volume: str, component_bp: str) -> int:
    pairs = [
        (required_int_field(row, volume), required_int_field(row, component_bp)) for row in rows
    ]
    return weighted_average_bp(pairs) if total_of(rows, volume) else 0


def _completed(store: Store, period: str) -> tuple[list[Record], set[str]]:
    batches = period_rows(store, "vat_batch", "started_on", period, only_statuses=("completed",))
    return batches, {str(row["code"]) for row in batches}


def _style_row(style: str, rows: list[Record], curd_by_batch: dict[str, int]) -> dict[str, object]:
    milk, cheese = total_of(rows, "milk_volume_ml"), total_of(rows, "actual_cheese_grams")
    actual, expected = _bp(cheese, milk), _weighted_bp(rows, "milk_volume_ml", "expected_yield_bp")
    return {
        "cheese_style": style,
        "batches": len(rows),
        "milk_ml": milk,
        "cheese_grams": cheese,
        "whey_ml": total_of(rows, "whey_ml"),
        "curd_loss_net_grams": sum(curd_by_batch.get(str(row["code"]), 0) for row in rows),
        "actual_yield_bp": actual,
        "expected_yield_bp": expected,
        "yield_variance_bp": actual - expected,
    }


def mass_balance_report(store: Store, period: str) -> dict[str, object]:
    """Intake against completed vats for a YYYY-MM period.

    Inclusion rule: intake counts only loads received in the period
    with status accepted or processed. Archived loads are excluded
    and named, because archived is reached from both rejected and
    processed, so counting it would mix refused milk into the
    balance; received and rejected loads are likewise excluded and
    tallied by status. Vats count completed batches started in the
    period. ``unaccounted_ml`` is intake minus vat milk, signed:
    negative means vats drew on milk received before the period.
    ``output_gap_ml`` is vat milk minus cheese, whey, and net curd
    loss at the stated density. Daily gaps use the same inclusion
    rule per calendar day; the cumulative column can therefore
    cross zero inside the period.
    """
    first, last = period_bounds(period)
    received = period_rows(store, "milk_intake", "received_on", period)
    intake = [row for row in received if row["status"] in ("accepted", "processed")]
    excluded = count_by(
        (row for row in received if row["status"] not in ("accepted", "processed")), "status"
    )
    batches, codes = _completed(store, period)
    curd = [
        row
        for row in store.all_records("curd_loss_record")
        if row["status"] != "void" and str(row["batch"]) in codes
    ]
    curd_by_batch = sum_by(
        curd,
        "batch",
        lambda row: (
            required_int_field(row, "lost_grams") - required_int_field(row, "recovered_grams")
        ),
    )
    milk_in, milk_vats = total_of(intake, "volume_ml"), total_of(batches, "milk_volume_ml")
    cheese, whey = total_of(batches, "actual_cheese_grams"), total_of(batches, "whey_ml")
    curd_net = sum(curd_by_batch.values())
    actual, expected = (
        _bp(cheese, milk_vats),
        _weighted_bp(batches, "milk_volume_ml", "expected_yield_bp"),
    )
    suppliers = [
        {
            "supplier": code,
            "loads": len(rows),
            "volume_ml": total_of(rows, "volume_ml"),
            "share_bp": _bp(total_of(rows, "volume_ml"), milk_in),
            "weighted_fat_bp": _weighted_bp(rows, "volume_ml", "fat_bp"),
            "weighted_protein_bp": _weighted_bp(rows, "volume_ml", "protein_bp"),
        }
        for code, rows in grouped_by(intake, "supplier").items()
    ]
    suppliers.sort(key=lambda row: (-int(str(row["volume_ml"])), str(row["supplier"])))
    intake_by_day = sum_by(intake, "received_on", "volume_ml")
    vat_by_day = sum_by(batches, "started_on", "milk_volume_ml")
    daily: list[dict[str, object]] = []
    cumulative = 0
    for offset in range((last - first).days + 1):
        day = (first + timedelta(days=offset)).isoformat()
        gap = intake_by_day.get(day, 0) - vat_by_day.get(day, 0)
        cumulative += gap
        daily.append(
            {
                "date": day,
                "intake_ml": intake_by_day.get(day, 0),
                "vat_ml": vat_by_day.get(day, 0),
                "gap_ml": gap,
                "cumulative_unaccounted_ml": cumulative,
            }
        )
    worst = sorted(daily, key=lambda row: (-abs(int(str(row["gap_ml"]))), str(row["date"])))[:5]
    intake_balance_sections: dict[str, object] = {
        "intake_loads": len(intake),
        "excluded_intake_by_status": excluded,
        "archived_excluded_loads": excluded.get("archived", 0),
        "milk_in_ml": milk_in,
        "fat_solids_grams": _solids(intake, "volume_ml", "fat_bp"),
        "protein_solids_grams": _solids(intake, "volume_ml", "protein_bp"),
        "completed_batches": len(batches),
        "milk_to_vats_ml": milk_vats,
        "cheese_grams": cheese,
        "whey_ml": whey,
        "curd_loss_net_grams": curd_net,
        "output_gap_ml": milk_vats - cheese - whey - curd_net,
        "unaccounted_ml": milk_in - milk_vats,
        "closure_bp": _bp(milk_vats, milk_in),
        "actual_yield_bp": actual,
        "expected_yield_bp": expected,
        "yield_variance_bp": actual - expected,
        "by_style": [
            _style_row(style, rows, curd_by_batch)
            for style, rows in sorted(grouped_by(batches, "cheese_style").items())
        ],
        "by_supplier": suppliers,
        "daily": daily,
        "worst_gap_days": worst,
    }
    return analytics_report(period, _MASS_BALANCE_BASIS, intake_balance_sections)


def _component(
    sampled: list[Record], samples: dict[str, Record], component_bp: str
) -> dict[str, object]:
    """One component (fat/protein): vat-milk solids in vs whey out.

    Only sampled batches enter either side, so the loss ratio is
    like-for-like; retained is everything not measured in whey,
    which includes cheese, curd loss, and unmeasured streams.
    """
    milk_in = _solids(sampled, "milk_volume_ml", f"milk_{component_bp}")
    whey_out = sum(
        apply_bp(
            required_int_field(row, "whey_ml"),
            required_int_field(samples[str(row["code"])], component_bp),
        )
        for row in sampled
    )
    return {
        "milk_in_grams": milk_in,
        "whey_out_grams": whey_out,
        "retained_grams": milk_in - whey_out,
        "loss_to_whey_bp": _bp(whey_out, milk_in),
        "recovery_bp": _bp(milk_in - whey_out, milk_in),
    }


def fat_recovery_report(store: Store, period: str) -> dict[str, object]:
    """Fat and protein lost to whey for completed batches in a period.

    Whey quality samples carry residual fat/protein bp, joined to
    their batch's whey volume; the latest non-disposed sample per
    batch wins, so resampling corrects rather than double-counts.
    Unsampled batches are named with their whey volume and enter
    neither side of the ratios. Batches whose vat milk composition
    was never recorded (fat bp zero) are named separately, because
    their milk-side solids read as zero rather than unknown.
    """
    batches, codes = _completed(store, period)
    samples = latest_by(
        (
            row
            for row in store.all_records("whey_quality_sample")
            if str(row["batch"]) in codes and row["status"] != "disposed"
        ),
        "batch",
        "sampled_on",
        "code",
    )
    sampled = [row for row in batches if str(row["code"]) in samples]
    unsampled = [row for row in batches if str(row["code"]) not in samples]
    by_style = []
    for style, rows in sorted(grouped_by(batches, "cheese_style").items()):
        style_sampled = [row for row in rows if str(row["code"]) in samples]
        loss = {
            name: _component(style_sampled, samples, f"{name}_bp")["loss_to_whey_bp"]
            for name in ("fat", "protein")
        }
        by_style.append(
            {
                "cheese_style": style,
                "batches": len(rows),
                "sampled_batches": len(style_sampled),
                "fat_loss_to_whey_bp": loss["fat"],
                "protein_loss_to_whey_bp": loss["protein"],
            }
        )
    whey_ml, sampled_whey = total_of(batches, "whey_ml"), total_of(sampled, "whey_ml")
    batch_balance_sections: dict[str, object] = {
        "completed_batches": len(batches),
        "sampled_batches": len(sampled),
        "unsampled_batches": len(unsampled),
        "unsampled_whey_ml": total_of(unsampled, "whey_ml"),
        "whey_ml": whey_ml,
        "sampled_whey_ml": sampled_whey,
        "sample_coverage_bp": _bp(sampled_whey, whey_ml),
        "composition_missing_batches": sum(
            1 for row in batches if not required_int_field(row, "milk_fat_bp")
        ),
        "fat": _component(sampled, samples, "fat_bp"),
        "protein": _component(sampled, samples, "protein_bp"),
        "by_style": by_style,
    }
    return analytics_report(period, _MASS_BALANCE_BASIS, batch_balance_sections)
