"""Slot, renewal, and payment cells for supplier integrity."""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_supplier_coverage import supplier_day
from creamline.domain_suppliers import paid_loads, weighted_composition
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    ratio_bp_or_none,
    sum_by,
    total_of,
)
from creamline.units import apply_bp, int_field, per_of


def renewal_cells(renewals: list[Record], contracts: list[Record]) -> dict[str, object]:
    """Renewal proposals against successor contracts."""
    contracts_by_code = {str(row["code"]): row for row in contracts}
    renewal_rows: dict[str, dict[str, object]] = {}
    for row in sorted(renewals, key=lambda item: str(item["code"])):
        contract = contracts_by_code.get(str(row["contract"]))
        successors = sorted(
            (
                candidate
                for candidate in contracts
                if str(candidate["supplier"]) == str(row["supplier"])
                and str(candidate["code"]) != str(row["contract"])
                and str(candidate["starts_on"]) == str(row["proposed_starts_on"])
            ),
            key=lambda candidate: str(candidate["code"]),
        )
        successor = successors[0] if successors else None
        contract_base = (
            int_field(contract, "base_price_cents_per_litre") if contract is not None else 0
        )
        price_change_bp = int_field(row, "price_change_bp")
        implied_base = contract_base + apply_bp(contract_base, price_change_bp)
        successor_base = (
            int_field(successor, "base_price_cents_per_litre") if successor is not None else None
        )
        renewal_rows[str(row["code"])] = {
            "contract": str(row["contract"]),
            "supplier": str(row["supplier"]),
            "status": str(row["status"]),
            "proposed_starts_on": str(row["proposed_starts_on"]),
            "proposed_ends_on": str(row["proposed_ends_on"]),
            "term_days": (
                supplier_day(row, "proposed_ends_on") - supplier_day(row, "proposed_starts_on")
            ).days
            + 1,
            "gap_days": (
                supplier_day(row, "proposed_starts_on") - supplier_day(contract, "ends_on")
            ).days
            - 1
            if contract is not None
            else None,
            "price_change_bp": price_change_bp,
            "contract_base_cents_per_litre": contract_base if contract is not None else None,
            "implied_base_cents_per_litre": implied_base if contract is not None else None,
            "successor_contract": str(successor["code"]) if successor is not None else None,
            "successor_status": str(successor["status"]) if successor is not None else None,
            "successor_base_cents_per_litre": successor_base,
            "successor_base_variance_cents": (
                successor_base - implied_base if successor_base is not None else None
            ),
        }

    def renewal_codes(status: str, has_successor: bool) -> list[str]:
        return sorted(
            code
            for code, row in renewal_rows.items()
            if row["status"] == status and (row["successor_contract"] is not None) is has_successor
        )

    return {
        "renewals": len(renewals),
        "renewals_by_status": count_by(renewals, "status"),
        "price_change_bp": distribution(int_field(row, "price_change_bp") for row in renewals),
        "term_days": distribution(int(str(row["term_days"])) for row in renewal_rows.values()),
        "accepted_with_successor": renewal_codes("accepted", True),
        "accepted_without_successor": renewal_codes("accepted", False),
        "proposed_without_successor": renewal_codes("proposed", False),
        "by_renewal": renewal_rows,
    }


def _status_totals(rows: list[Record], field: str) -> dict[str, int]:
    return dict(sorted(sum_by(rows, "status", field).items()))


def _supplier_sum(rows: list[Record], field: str, status: str | None = None) -> dict[str, int]:
    kept = [row for row in rows if status is None or row["status"] == status]
    return sum_by(kept, "supplier", field)


def payment_cells(runs: list[Record], lines: list[Record], deductions: list[Record],
                  bonuses: list[Record], levies: list[Record], advices: list[Record],
                  loads: list[Record]) -> dict[str, object]:  # fmt: skip
    """Payment lines against loads, charges, bonuses, and advices."""
    accepted = paid_loads(loads)
    live_lines = [row for row in lines if row["status"] != "void"]
    gross_cents = total_of(live_lines, "gross_cents")
    deductions_cents = total_of(live_lines, "deductions_cents")
    bonus_cents = total_of(live_lines, "bonus_cents")
    net_cents = total_of(live_lines, "net_cents")
    paid_volume_ml = total_of(live_lines, "volume_ml")
    accepted_volume_ml = total_of(accepted, "volume_ml")
    advice_by_line = grouped_by(advices, "line")
    lags = [
        (supplier_day(row, "acknowledged_on") - supplier_day(row, "issued_on")).days
        for row in advices
        if row.get("acknowledged_on")
    ]
    maps = {
        "accepted_loads": count_by(accepted, "supplier"),
        "accepted_volume_ml": _supplier_sum(accepted, "volume_ml"),
        "paid_loads": _supplier_sum(live_lines, "loads"),
        "paid_volume_ml": _supplier_sum(live_lines, "volume_ml"),
        "gross_cents": _supplier_sum(live_lines, "gross_cents"),
        "deductions_cents": _supplier_sum(live_lines, "deductions_cents"),
        "bonus_cents": _supplier_sum(live_lines, "bonus_cents"),
        "net_cents": _supplier_sum(live_lines, "net_cents"),
        "applied_deduction_cents": _supplier_sum(deductions, "amount_cents", "applied"),
        "assessed_deduction_cents": _supplier_sum(deductions, "amount_cents", "assessed"),
        "paid_bonus_cents": _supplier_sum(bonuses, "earned_cents", "paid"),
        "levy_cents": {
            supplier: _supplier_sum(levies, "amount_cents", "assessed").get(supplier, 0)
            + _supplier_sum(levies, "amount_cents", "applied").get(supplier, 0)
            for supplier in {str(row["supplier"]) for row in levies}
        },
    }
    supplier_names = sorted(set().union(*(set(values) for values in maps.values())))
    supplier_rows: dict[str, object] = {}
    for supplier in supplier_names:
        supplier_row = {name: values.get(supplier, 0) for name, values in maps.items()}
        supplier_row["volume_variance_ml"] = (
            supplier_row["paid_volume_ml"] - supplier_row["accepted_volume_ml"]
        )
        supplier_rows[supplier] = supplier_row
    bonus_rows: dict[str, object] = {}
    for row in sorted(bonuses, key=lambda item: str(item["code"])):
        supplier_accepted_ml = maps["accepted_volume_ml"].get(str(row["supplier"]), 0)
        bonus_rows[str(row["code"])] = {
            "supplier": str(row["supplier"]),
            "status": str(row["status"]),
            "threshold_ml": int_field(row, "threshold_ml"),
            "delivered_ml": int_field(row, "delivered_ml"),
            "attainment_bp": ratio_bp_or_none(
                int_field(row, "delivered_ml"), int_field(row, "threshold_ml")
            ),
            "rate_cents_per_litre": int_field(row, "rate_cents_per_litre"),
            "earned_cents": int_field(row, "earned_cents"),
            "accepted_volume_ml": supplier_accepted_ml,
            "delivered_variance_ml": int_field(row, "delivered_ml") - supplier_accepted_ml,
        }

    def line_weighted(field: str) -> int | None:
        if not paid_volume_ml:
            return None
        return (
            sum(int_field(row, "volume_ml") * int_field(row, field) for row in live_lines)
            // paid_volume_ml
        )

    levy_cents = sum(
        int_field(row, "amount_cents") for row in levies if row["status"] in ("assessed", "applied")
    )
    return {
        "runs": len(runs),
        "runs_by_status": count_by(runs, "status"),
        "run_total_cents": total_of(runs, "total_cents"),
        "run_total_variance_cents": total_of(runs, "total_cents") - net_cents,
        "lines": len(live_lines),
        "paid_loads": total_of(live_lines, "loads"),
        "paid_volume_ml": paid_volume_ml,
        "accepted_loads": len(accepted),
        "accepted_volume_ml": accepted_volume_ml,
        "load_variance": total_of(live_lines, "loads") - len(accepted),
        "volume_variance_ml": paid_volume_ml - accepted_volume_ml,
        "weighted_fat_bp": weighted_composition(accepted, "fat_bp") if accepted else None,
        "weighted_protein_bp": (weighted_composition(accepted, "protein_bp") if accepted else None),
        "line_weighted_fat_bp": line_weighted("weighted_fat_bp"),
        "line_weighted_protein_bp": line_weighted("weighted_protein_bp"),
        "gross_cents": gross_cents,
        "deductions_cents": deductions_cents,
        "bonus_cents": bonus_cents,
        "net_cents": net_cents,
        "line_reconciliation_variance_cents": gross_cents
        + bonus_cents
        - deductions_cents
        - net_cents,
        "gross_cents_per_paid_litre": per_of(gross_cents, paid_volume_ml, 1000),
        "net_cents_per_paid_litre": per_of(net_cents, paid_volume_ml, 1000),
        "net_cents_per_accepted_litre": per_of(net_cents, accepted_volume_ml, 1000),
        "deduction_share_bp": ratio_bp_or_none(deductions_cents, gross_cents),
        "bonus_share_bp": ratio_bp_or_none(bonus_cents, gross_cents),
        "deduction_totals_by_status": _status_totals(deductions, "amount_cents"),
        "deductions_by_reason_cents": dict(
            sorted(sum_by(deductions, "reason", "amount_cents").items())
        ),
        "bonus_totals_by_status": _status_totals(bonuses, "earned_cents"),
        "levy_totals_by_status": _status_totals(levies, "amount_cents"),
        "levy_cents": levy_cents,
        "advices": len(advices),
        "advices_by_status": count_by(advices, "status"),
        "advices_by_method": count_by(advices, "method"),
        "acknowledgement_lag_days": distribution(lags),
        "lines_without_advice": sorted(
            str(row["code"]) for row in live_lines if str(row["code"]) not in advice_by_line
        ),
        "disputed_advice_codes": sorted(
            str(row["code"]) for row in advices if row["status"] == "disputed"
        ),
        "by_supplier": supplier_rows,
        "by_bonus": bonus_rows,
    }
