"""Whey fulfilment cells: disposition, contract, weekday, samples.

Pure builders over rows the fulfilment report already scanned, so
the cells state the same cohort three ways without a second scan.
Protein is weighted by volume: a batch's protein units are volume
times protein basis points, and a cell's weighted protein is those
units over its stated-protein volume, floored. Batches stating no
protein stand apart by code instead of diluting the weight.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.summaries import (
    cells_of,
    count_by,
    distribution,
    grouped_by,
    in_period,
    ratio_bp_or_none,
    sorted_codes,
)
from creamline.units import date_of, int_field, per_of

_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _protein_units(batch: Record) -> int:
    return int_field(batch, "volume_ml") * int_field(batch, "protein_bp")


def _disposition_cell(disposition_rows: list[Record]) -> dict[str, object]:
    stated = [b for b in disposition_rows if b.get("protein_bp") is not None]
    stated_ml = sum(int_field(batch, "volume_ml") for batch in stated)
    disposition_ml = sum(int_field(b, "volume_ml") for b in disposition_rows)
    return {
        "batches": len(disposition_rows),
        "volume_ml": disposition_ml,
        "by_status": count_by(disposition_rows, "status"),
        "mean_batch_ml": per_of(disposition_ml, len(disposition_rows)),
        "protein_stated_ml": stated_ml,
        "weighted_protein_bp": per_of(sum(_protein_units(batch) for batch in stated), stated_ml),
        "protein_missing_codes": sorted_codes(
            disposition_rows, lambda batch: batch.get("protein_bp") is None
        ),
    }


def disposition_cells(cohort: list[Record]) -> dict[str, dict[str, object]]:
    """Volume, status, and weighted protein per whey disposition."""
    return cells_of(grouped_by(cohort, "disposition"), _disposition_cell)


def contract_cells(rows: dict[str, dict[str, object]]) -> dict[str, object]:
    """Buyer and fulfilment spread across the overlapping contracts."""
    fulfilments = [
        int(str(row["fulfilment_bp"])) for row in rows.values() if row["fulfilment_bp"] is not None
    ]
    buyers = sorted({str(row["buyer"]) for row in rows.values()})
    return {
        "buyers": buyers,
        "buyer_count": len(buyers),
        "fulfilment_bp": distribution(fulfilments),
        "short_contracts": sorted(
            code for code, row in rows.items() if int(str(row["shortfall_ml"])) > 0
        ),
        "met_contracts": sorted(
            code
            for code, row in rows.items()
            if int(str(row["pro_rated_minimum_ml"])) > 0 and int(str(row["shortfall_ml"])) == 0
        ),
        "total_covered_value_cents": sum(
            int(str(row["covered_value_cents"])) for row in rows.values()
        ),
        "total_shortfall_ml": sum(int(str(row["shortfall_ml"])) for row in rows.values()),
    }


def _weekday_name(batch: Record) -> str:
    day = date_of(batch.get("collected_on"))
    return _WEEKDAYS[day.weekday()] if day is not None else "undated"


def weekday_cells(cohort: list[Record]) -> dict[str, dict[str, object]]:
    """Collected volume by weekday, weekend share stated apart."""

    def cell(rows: list[Record]) -> dict[str, object]:
        volume = sum(int_field(batch, "volume_ml") for batch in rows)
        feed = sum(
            int_field(batch, "volume_ml")
            for batch in rows
            if batch["status"] == "used" and batch["disposition"] == "animal_feed"
        )
        return {"batches": len(rows), "volume_ml": volume, "feed_ml": feed}

    cells = cells_of(grouped_by(cohort, _weekday_name), cell)
    weekend_ml = sum(
        int(str(cells[name]["volume_ml"])) for name in ("saturday", "sunday") if name in cells
    )
    total_ml = sum(int_field(batch, "volume_ml") for batch in cohort)
    cells["weekend"] = {
        "volume_ml": weekend_ml,
        "share_bp": ratio_bp_or_none(weekend_ml, total_ml),
    }
    return cells


def _sample_cell(sample_rows: list[Record]) -> dict[str, object]:
    return {
        "samples": len(sample_rows),
        "by_status": count_by(sample_rows, "status"),
        "fat_bp": distribution(int_field(row, "fat_bp") for row in sample_rows),
        "protein_bp": distribution(int_field(row, "protein_bp") for row in sample_rows),
        "ph_milli": distribution(
            int_field(row, "ph_milli") for row in sample_rows if row.get("ph_milli")
        ),
        "vat_batches": len({str(row["batch"]) for row in sample_rows}),
    }


def sample_section(samples: list[Record], cohort: list[Record], period: str) -> dict[str, object]:
    """Samples in the period and the whey volume they judged.

    A sample judges its vat batch, so judged volume is the cohort
    volume whose vat batch any in-period sample names; cohort
    batches from unjudged vat batches stand apart by code.
    """
    dated = in_period(samples, "sampled_on", period)
    judged_vats = {str(row["batch"]) for row in dated}
    judged = [batch for batch in cohort if str(batch["batch"]) in judged_vats]
    unjudged = [batch for batch in cohort if str(batch["batch"]) not in judged_vats]
    judged_ml = sum(int_field(batch, "volume_ml") for batch in judged)
    cohort_ml = sum(int_field(batch, "volume_ml") for batch in cohort)
    held = [row for row in dated if row["status"] == "held"]
    return {
        "sampled": len(dated),
        "by_disposition": cells_of(grouped_by(dated, "disposition"), _sample_cell),
        "held_codes": sorted(str(row["code"]) for row in held),
        "held_share_bp": ratio_bp_or_none(len(held), len(dated)),
        "judged_ml": judged_ml,
        "judged_share_bp": ratio_bp_or_none(judged_ml, cohort_ml),
        "unjudged_codes": sorted(str(batch["code"]) for batch in unjudged),
        "unjudged_ml": sum(int_field(batch, "volume_ml") for batch in unjudged),
    }
