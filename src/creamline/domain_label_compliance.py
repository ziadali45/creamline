"""Label compliance: proof-to-pack governance for one period.

Quality analytics state the proof register -- approval rate, draft
age, missing panels -- and packaging economics state label counts
against spoilage allowance. Neither joins the two: a packaging
run names its product as free text and a proof names its product
the same way, so governance is that exact-text join, dated. A run
is governed when an approved proof for its product was proofed on
or before the day it packed; the governing proof is the latest
such approval, by proofed date then label version. A run packed
before its product's first approval, or for a product with no
approved proof at all, stands named rather than averaged away.

Approval already requires both panels declared, so a governed run
is panel-complete by construction; the exposure is timing and
coverage, not panels. Label batches printed in the period join
through their run to the same governing proof, so a batch printed
before approval is visible even when the run packed after it.
Reprints join batch to run to product, stating which products and
templates actually needed patching. No artwork file, barcode, or
print cost is recorded: those figures are ``None`` with basis.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_label_sections import lot_exposure, product_cells, proof_churn, reprint_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import count_by, distribution, grouped_by, in_period, ratio_bp_or_none
from creamline.units import date_of, int_field, int_value, previous_period

_LABEL_COMPLIANCE_BASIS = {
    "cohort": "packaging runs packed in the period, abandoned beside; "
    "label batches and reprints dated in the period on their own dates",
    "governance": "exact product_name join to approved proofs proofed "
    "on or before packed_on; latest proofed date, then highest version",
    "before_approval": "an approved proof exists for the product but "
    "every approval was proofed after the run packed",
    "unproven": "no approved proof for the run's product at any date; "
    "draft and rejected proofs do not govern",
    "proof_age": "packed_on minus governing proofed_on in days, over governed runs only",
    "printing": "label batches printed in the period judged against "
    "the proof governing their run at its packed_on date",
    "reprints": "recorded reprints in the period joined batch to run "
    "to product; void reprints beside",
    "churn": "proofs proofed in the period by product, with version "
    "gaps against the highest version stated",
    "lots": "finished lots packed in the period split by whether an "
    "approved proof governed their product on a period run, at list value",
    "previous": "the same governed and ungoverned derivations over "
    "the previous period; deltas are current less previous",
}

_LABEL_COMPLIANCE_GAPS = {
    "artwork_reference": None,
    "barcode": None,
    "print_cost_cents": None,
    "proof_approver": None,
    "label_stock_batch": None,
}


def _approved_by_product(proofs: list[Record]) -> dict[str, list[Record]]:
    approved = [proof for proof in proofs if proof["status"] == "approved"]
    return grouped_by(approved, "product_name")


def _governing(proofs: list[Record], packed: date) -> Record | None:
    """Latest approved proof on or before packing, version breaking ties."""
    eligible = [
        proof
        for proof in proofs
        if (proofed := date_of(proof.get("proofed_on"))) is not None and proofed <= packed
    ]
    if not eligible:
        return None
    return max(
        eligible,
        key=lambda proof: (str(proof["proofed_on"]), int_field(proof, "label_version")),
    )


def _classify(
    runs: list[Record], approved: dict[str, list[Record]]
) -> tuple[list[tuple[Record, Record]], list[Record], list[Record]]:
    """Runs split governed, packed-before-approval, and unproven."""
    governed: list[tuple[Record, Record]] = []
    early: list[Record] = []
    unproven: list[Record] = []
    for run in runs:
        packed = date_of(run.get("packed_on"))
        product_proofs = approved.get(str(run["product_name"]), [])
        proof = _governing(product_proofs, packed) if packed is not None else None
        if proof is not None:
            governed.append((run, proof))
        elif product_proofs:
            early.append(run)
        else:
            unproven.append(run)
    return governed, early, unproven


def _run_units(runs: list[Record]) -> int:
    return sum(int_field(run, "units") for run in runs)


def _headline(runs: list[Record], proofs: list[Record], period: str) -> dict[str, int | None]:
    """Governed and ungoverned run figures for one period."""
    dated = in_period(runs, "packed_on", period)
    cohort = [run for run in dated if run["status"] != "abandoned"]
    governed, early, unproven = _classify(cohort, _approved_by_product(proofs))
    governed_runs = [run for run, _proof in governed]
    return {
        "runs": len(cohort),
        "units": _run_units(cohort),
        "governed_runs": len(governed),
        "governed_units": _run_units(governed_runs),
        "before_approval_runs": len(early),
        "unproven_runs": len(unproven),
        "governed_share_bp": ratio_bp_or_none(len(governed), len(cohort)),
    }


def _printing_section(
    batches: list[Record],
    runs_by_code: dict[str, Record],
    approved: dict[str, list[Record]],
    period: str,
) -> dict[str, object]:
    """Label batches printed in the period against governing proofs."""
    printed = in_period(batches, "printed_on", period)
    live = [batch for batch in printed if batch["status"] != "void"]
    before_proof: list[Record] = []
    orphan: list[Record] = []
    lags: list[int] = []
    for batch in live:
        run = runs_by_code.get(str(batch["run"]))
        if run is None:
            orphan.append(batch)
        packed = date_of(run.get("packed_on")) if run is not None else None
        proof = (
            _governing(approved.get(str(run["product_name"]), []), packed)
            if run is not None and packed is not None
            else None
        )
        printed_on = date_of(batch.get("printed_on"))
        if run is not None and (proof is None or printed_on is None):
            before_proof.append(batch)
        proofed = date_of(proof.get("proofed_on")) if proof is not None else None
        if proofed is not None and printed_on is not None and printed_on < proofed:
            before_proof.append(batch)
        elif proofed is not None and printed_on is not None:
            lags.append((printed_on - proofed).days)
    return {
        "batches": len(live),
        "labels": sum(int_field(batch, "label_count") for batch in live),
        "by_status": count_by(live, "status"),
        "void_beside": len(printed) - len(live),
        "template_unstated": sum(1 for batch in live if not str(batch.get("template") or "")),
        "printed_before_proof_codes": sorted(str(batch["code"]) for batch in before_proof),
        "orphan_run_codes": sorted(str(batch["code"]) for batch in orphan),
        "proof_to_print_lag_days": distribution(lags),
    }


def label_compliance_report(store: Store, period: str) -> dict[str, object]:
    """Proof governance over one period's packing and printing."""
    runs = store.all_records("packaging_run")
    proofs = store.all_records("label_proof")
    batches = store.all_records("label_batch")
    reprints = store.all_records("label_reprint")
    lots = store.all_records("finished_lot")
    dated = in_period(runs, "packed_on", period)
    cohort = [run for run in dated if run["status"] != "abandoned"]
    approved = _approved_by_product(proofs)
    governed, early, unproven = _classify(cohort, approved)
    governed_runs = [run for run, _proof in governed]
    ages = [
        (packed - proofed).days
        for run, proof in governed
        if (packed := date_of(run.get("packed_on"))) is not None
        and (proofed := date_of(proof.get("proofed_on"))) is not None
    ]
    headline = _headline(runs, proofs, period)
    previous = _headline(runs, proofs, previous_period(period))
    runs_by_code = {str(run["code"]): run for run in runs}
    batches_by_code = {str(batch["code"]): batch for batch in batches}
    label_previous = previous_section(period, previous,
        governed_delta_runs=int_value(headline["governed_runs"])
        - int_value(previous["governed_runs"]),
        governed_units_delta=int_value(headline["governed_units"])
        - int_value(previous["governed_units"]))  # fmt: skip
    label_sections: dict[str, object] = {
        "cohort": {
            "runs": len(cohort),
            "abandoned_beside": len(dated) - len(cohort),
            "units": _run_units(cohort),
            "by_status": count_by(cohort, "status"),
            "products": len({str(run["product_name"]) for run in cohort}),
        },
        "governance": {
            "governed_runs": len(governed),
            "governed_units": _run_units(governed_runs),
            "governed_share_bp": ratio_bp_or_none(len(governed), len(cohort)),
            "governed_units_share_bp": ratio_bp_or_none(
                _run_units(governed_runs), _run_units(cohort)
            ),
            "before_approval_codes": sorted(str(run["code"]) for run in early),
            "before_approval_units": _run_units(early),
            "unproven_codes": sorted(str(run["code"]) for run in unproven),
            "unproven_units": _run_units(unproven),
            "governing_versions": distribution(
                int_field(proof, "label_version") for _run, proof in governed
            ),
            "proof_age_days": distribution(ages),
        },
        "printing": _printing_section(batches, runs_by_code, approved, period),
        "cells": {
            "product": product_cells(cohort, governed, early, unproven),
            "reprint": reprint_cells(reprints, batches_by_code, runs_by_code, period),
        },
        "churn": proof_churn(proofs, period),
        "lots": lot_exposure(lots, {str(run["product_name"]) for run, _proof in governed}, period),
        "previous": label_previous,
    }
    return analytics_report(
        period, _LABEL_COMPLIANCE_BASIS, label_sections, gaps=dict(_LABEL_COMPLIANCE_GAPS)
    )
