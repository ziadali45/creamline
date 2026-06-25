"""Handover chain cells: party, chain length, shipment coverage.

Pure builders over rows the chain report already scanned. Party
cells count giving and receiving separately, so a party that only
ever receives -- a sink where custody ends unrecorded -- is
visible. Chain cells state how many handovers each touched
shipment's whole chain holds, not only the period's links.
Shipment cells price the uncovered exposure in units, the only
quantity a shipment states.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_distribution import EXCURSION_LIMIT_MDEG
from creamline.summaries import (
    cells_of,
    count_by,
    distribution,
    grouped_by,
    in_period,
    ratio_bp_or_none,
)
from creamline.units import date_of, int_field


def party_cells(cohort: list[Record]) -> dict[str, object]:
    """Giving, receiving, warmth, and disputes per named party."""
    parties = sorted(
        {str(row["from_party"]) for row in cohort} | {str(row["to_party"]) for row in cohort}
    )
    handover_cells: dict[str, dict[str, object]] = {}
    for party in parties:
        giving = [row for row in cohort if str(row["from_party"]) == party]
        receiving = [row for row in cohort if str(row["to_party"]) == party]
        touched = giving + receiving
        handover_cells[party] = {
            "giving": len(giving),
            "receiving": len(receiving),
            "warm_touched": sum(
                1 for row in touched if int_field(row, "temperature_mdeg") > EXCURSION_LIMIT_MDEG
            ),
            "disputed_touched": sum(1 for row in touched if row["status"] == "disputed"),
            "mean_temperature_mdeg": (
                sum(int_field(row, "temperature_mdeg") for row in touched) // len(touched)
                if touched
                else None
            ),
        }
    sinks = sorted(party for party, cell in handover_cells.items() if cell["giving"] == 0)
    sources = sorted(party for party, cell in handover_cells.items() if cell["receiving"] == 0)
    return {"by_party": handover_cells, "sink_parties": sinks, "source_parties": sources}


def chain_cells(handovers: list[Record], cohort: list[Record]) -> dict[str, object]:
    """Whole-chain length and status for shipments touched in period."""
    touched = {str(row["shipment"]) for row in cohort}
    chains = {
        code: rows for code, rows in grouped_by(handovers, "shipment").items() if code in touched
    }
    lengths = [len(rows) for rows in chains.values()]
    return {
        "shipments_touched": len(chains),
        "chain_length": distribution(lengths),
        "single_handover_shipments": sorted(
            code for code, rows in chains.items() if len(rows) == 1
        ),
        "longest_chain_shipments": sorted(
            code for code, rows in chains.items() if lengths and len(rows) == max(lengths)
        ),
        "by_shipment": cells_of(
            chains,
            lambda rows: {
                "handovers": len(rows),
                "by_status": count_by(rows, "status"),
                "warmest_mdeg": max(int_field(row, "temperature_mdeg") for row in rows),
                "seals_stated": len({str(row.get("seal_number") or "") for row in rows} - {""}),
            },
        ),
    }


def shipment_cells(
    shipments: list[Record],
    handovers: list[Record],
    shipments_by_code: dict[str, Record],
    period: str,
) -> dict[str, object]:
    """Delivered coverage and warm-custody units for the period."""
    delivered = [
        row for row in in_period(shipments, "delivered_on", period) if row["status"] == "delivered"
    ]
    handed = {str(row["shipment"]) for row in handovers}
    uncovered = [row for row in delivered if str(row["code"]) not in handed]
    covered = [row for row in delivered if str(row["code"]) in handed]
    warm_shipments = {
        str(row["shipment"])
        for row in in_period(handovers, "handed_over_on", period)
        if int_field(row, "temperature_mdeg") > EXCURSION_LIMIT_MDEG
    }
    warm_units = sum(
        int_field(shipments_by_code[code], "units")
        for code in warm_shipments
        if code in shipments_by_code
    )
    return {
        "delivered_shipments": len(delivered),
        "delivered_units": sum(int_field(row, "units") for row in delivered),
        "covered_shipments": len(covered),
        "coverage_bp": ratio_bp_or_none(len(covered), len(delivered)),
        "uncovered_codes": sorted(str(row["code"]) for row in uncovered),
        "uncovered_units": sum(int_field(row, "units") for row in uncovered),
        "warm_shipments": sorted(warm_shipments),
        "warm_units": warm_units,
        "returned_beside": sum(
            1 for row in in_period(shipments, "delivered_on", period) if row["status"] == "returned"
        ),
    }


def dispute_section(handovers: list[Record], period: str, period_end: date) -> dict[str, object]:
    """Disputed custody in the period and its age at period end.

    A dispute is dated by its handover, not by when it was raised,
    because no dispute date is recorded; age is therefore days
    from handover to period end for disputes still open then.
    Resolved handovers in the period are the closed side of the
    same register, with their temperature spread stated.
    """
    cohort = in_period(handovers, "handed_over_on", period)
    disputed = [row for row in cohort if row["status"] == "disputed"]
    resolved = [row for row in cohort if row["status"] == "resolved"]
    ages = [
        (period_end - handed).days
        for row in disputed
        if (handed := date_of(row.get("handed_over_on"))) is not None
    ]
    return {
        "disputed": len(disputed),
        "disputed_codes": sorted(str(row["code"]) for row in disputed),
        "dispute_age_days": distribution(ages),
        "disputed_warm": sum(
            1 for row in disputed if int_field(row, "temperature_mdeg") > EXCURSION_LIMIT_MDEG
        ),
        "resolved": len(resolved),
        "resolved_codes": sorted(str(row["code"]) for row in resolved),
        "resolved_temperature_mdeg": distribution(
            int_field(row, "temperature_mdeg") for row in resolved
        ),
        "note_unstated_disputes": sum(
            1 for row in disputed if not str(row.get("dispute_note") or "").strip()
        ),
    }
