"""Label compliance cells: product, reprint, and proof churn.

Pure builders over rows the compliance report already scanned.
Product cells restate the governance split per product name, so a
single unproven product cannot hide inside a healthy total.
Reprint cells join through label batch and run to product and
template; a reprint whose batch or run is missing stands apart by
code instead of dropping out of the join. Churn states version
gaps: versions a product skipped between its first and highest
proofed version in the period.
"""

from __future__ import annotations

from collections.abc import Callable

from creamline.declarations import Record
from creamline.summaries import cells_of, count_by, grouped_by, in_period, ratio_bp_or_none
from creamline.units import int_field


def _product_cell(
    product_runs: list[Record],
    governed_codes: set[str],
    early_codes: set[str],
) -> dict[str, object]:
    governed = [run for run in product_runs if str(run["code"]) in governed_codes]
    early = [run for run in product_runs if str(run["code"]) in early_codes]
    return {
        "runs": len(product_runs),
        "units": sum(int_field(run, "units") for run in product_runs),
        "governed_runs": len(governed),
        "governed_share_bp": ratio_bp_or_none(len(governed), len(product_runs)),
        "before_approval_runs": len(early),
        "unproven_runs": len(product_runs) - len(governed) - len(early),
    }


def product_cells(
    cohort: list[Record],
    governed: list[tuple[Record, Record]],
    early: list[Record],
    unproven: list[Record],
) -> dict[str, dict[str, object]]:
    """Governance split per product packed in the period."""
    governed_codes = {str(run["code"]) for run, _proof in governed}
    early_codes = {str(run["code"]) for run in early}
    _ = unproven  # named in the governance section; cells derive it
    return cells_of(
        grouped_by(cohort, "product_name"),
        lambda product_runs: _product_cell(product_runs, governed_codes, early_codes),
    )


def _reprint_join(
    reprint: Record,
    batches_by_code: dict[str, Record],
    runs_by_code: dict[str, Record],
) -> tuple[str, str] | None:
    """Product and template a reprint patches, or None if unjoined."""
    batch = batches_by_code.get(str(reprint["label_batch"]))
    if batch is None:
        return None
    run = runs_by_code.get(str(batch["run"]))
    if run is None:
        return None
    template = str(batch.get("template") or "(unstated)")
    return str(run["product_name"]), template


def reprint_cells(
    reprints: list[Record],
    batches_by_code: dict[str, Record],
    runs_by_code: dict[str, Record],
    period: str,
) -> dict[str, object]:
    """Recorded reprints in the period by product, template, reason."""
    dated = in_period(reprints, "reprinted_on", period)
    recorded = [row for row in dated if row["status"] == "recorded"]
    joined: list[tuple[Record, str, str]] = []
    unjoined: list[Record] = []
    for reprint in recorded:
        target = _reprint_join(reprint, batches_by_code, runs_by_code)
        if target is None:
            unjoined.append(reprint)
        else:
            joined.append((reprint, target[0], target[1]))

    def units_by(key_of: Callable[[tuple[Record, str, str]], str]) -> dict[str, int]:
        totals: dict[str, int] = {}
        for entry in joined:
            totals[key_of(entry)] = totals.get(key_of(entry), 0) + int_field(entry[0], "units")
        return dict(sorted(totals.items()))

    reason_units: dict[str, int] = {}
    for reprint in recorded:
        reason = str(reprint["reason"])
        reason_units[reason] = reason_units.get(reason, 0) + int_field(reprint, "units")
    return {
        "reprints": len(recorded),
        "units": sum(int_field(row, "units") for row in recorded),
        "void_beside": len(dated) - len(recorded),
        "by_reason_units": dict(sorted(reason_units.items())),
        "by_product_units": units_by(lambda entry: entry[1]),
        "by_template_units": units_by(lambda entry: entry[2]),
        "unjoined_codes": sorted(str(row["code"]) for row in unjoined),
        "repeat_batches": sorted(
            code for code, rows in grouped_by(recorded, "label_batch").items() if len(rows) >= 2
        ),
    }


def _churn_cell(product_proofs: list[Record]) -> dict[str, object]:
    versions = sorted({int_field(proof, "label_version") for proof in product_proofs})
    highest = versions[-1] if versions else 0
    return {
        "proofs": len(product_proofs),
        "by_status": count_by(product_proofs, "status"),
        "versions": versions,
        "highest_version": highest,
        "version_gaps": [v for v in range(versions[0], highest) if v not in versions]
        if versions
        else [],
        "proofers": sorted({str(proof["proofed_by"]) for proof in product_proofs}),
    }


def proof_churn(proofs: list[Record], period: str) -> dict[str, object]:
    """Proofs proofed in the period, per product, with recovery.

    A product recovered when a rejection in the period is followed
    by an approval for the same product, whenever proofed; the
    approval may sit after the period and still be the recovery.
    """
    dated = in_period(proofs, "proofed_on", period)
    rejected = [proof for proof in dated if proof["status"] == "rejected"]
    approved = [proof for proof in proofs if proof["status"] == "approved"]
    recovered = sorted(
        {
            str(proof["product_name"])
            for proof in rejected
            if any(
                str(other["product_name"]) == str(proof["product_name"])
                and str(other["proofed_on"]) > str(proof["proofed_on"])
                for other in approved
            )
        }
    )
    return {
        "proofs": len(dated),
        "by_status": count_by(dated, "status"),
        "products": len({str(proof["product_name"]) for proof in dated}),
        "recovered_products": recovered,
        "by_product": cells_of(grouped_by(dated, "product_name"), _churn_cell),
    }


def lot_exposure(
    lots: list[Record],
    governed_products: set[str],
    period: str,
) -> dict[str, object]:
    """Finished lots packed in the period, split by proof governance.

    A lot inherits its product name as free text like its run, so
    exposure is the same exact-text join stated in units and list
    value: lots whose product no approved proof governed at any
    run in the period carry the compliance exposure, valued at
    units times unit price so the size of the risk is priced.
    """
    dated = in_period(lots, "packed_on", period)
    exposed = [lot for lot in dated if str(lot["product_name"]) not in governed_products]
    covered = [lot for lot in dated if str(lot["product_name"]) in governed_products]

    def lot_value(rows: list[Record]) -> int:
        return sum(int_field(lot, "units") * int_field(lot, "unit_price_cents") for lot in rows)

    return {
        "lots": len(dated),
        "units": sum(int_field(lot, "units") for lot in dated),
        "value_cents": lot_value(dated),
        "by_status": count_by(dated, "status"),
        "by_channel": count_by(dated, "channel"),
        "governed_lots": len(covered),
        "governed_value_cents": lot_value(covered),
        "exposed_codes": sorted(str(lot["code"]) for lot in exposed),
        "exposed_units": sum(int_field(lot, "units") for lot in exposed),
        "exposed_value_cents": lot_value(exposed),
        "exposed_share_bp": ratio_bp_or_none(lot_value(exposed), lot_value(dated)),
    }
