"""Contract and schedule coverage cells for supplier integrity."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_suppliers import covering_contract, paid_loads
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import apply_bp, date_of, int_field

LIVE_CONTRACT = ("approved", "active")


def supplier_day(row: Record, field: str) -> date:
    parsed = date_of(row.get(field))
    if parsed is None:
        raise ValueError(f"{row.get('code')!r} has no {field} date")
    return parsed


def overlaps_period(row: Record, first: str, last: str, start: date, end: date) -> bool:
    return supplier_day(row, first) <= end and start <= supplier_day(row, last)


def covered_days(supplier_rows: list[Record], first: str, last: str, start: date, end: date) -> int:
    clipped = sorted(
        (max(start, supplier_day(row, first)), min(end, supplier_day(row, last)))
        for row in supplier_rows
        if overlaps_period(row, first, last, start, end)
    )
    total, cursor = 0, None
    for begins, finishes in clipped:
        if cursor is None or begins > cursor + timedelta(days=1):
            total += (finishes - begins).days + 1
        elif finishes > cursor:
            total += (finishes - cursor).days
        cursor = max(cursor, finishes) if cursor is not None else finishes
    return total


def load_coverage(accepted: list[Record], covered: Callable[[Record], bool]) -> dict[str, object]:
    inside = [row for row in accepted if covered(row)]
    outside = [row for row in accepted if not covered(row)]
    inside_ml = total_of(inside, "volume_ml")
    return {"covered_loads": len(inside), "covered_volume_ml": inside_ml,
            "covered_volume_bp": ratio_bp_or_none(inside_ml, total_of(accepted, "volume_ml")),
            "uncovered_loads": len(outside),
            "uncovered_volume_ml": total_of(outside, "volume_ml"),
            "uncovered_load_codes": sorted(str(row["code"]) for row in outside)}  # fmt: skip


def _coverage_rows(suppliers: list[Record], grouped: dict[str, list[Record]], first: str,
                   last: str, start: date, end: date, code_key: str,
                   ) -> tuple[dict[str, dict[str, object]], dict[str, object]]:  # fmt: skip
    period_days = (end - start).days + 1
    supplier_rows: dict[str, dict[str, object]] = {}
    for supplier in sorted(str(r["code"]) for r in suppliers if r["status"] == "active"):
        own = grouped.get(supplier, [])
        days = covered_days(own, first, last, start, end)
        supplier_rows[supplier] = {
            code_key: sorted(
                str(r["code"]) for r in own if overlaps_period(r, first, last, start, end)
            ),
            "coverage_days": days,
            "uncovered_days": period_days - days,
            "coverage_bp": ratio_bp_or_none(days, period_days),
        }
    total = sum(int(str(row["coverage_days"])) for row in supplier_rows.values())
    supplier_summary: dict[str, object] = {
        "active_coverage_days": total,
        "active_coverage_bp": ratio_bp_or_none(total, period_days * len(supplier_rows)),
        "fully_covered_suppliers": sorted(
            n for n, r in supplier_rows.items() if int(str(r["coverage_days"])) == period_days
        ),
        "partly_covered_suppliers": sorted(
            n for n, r in supplier_rows.items() if 0 < int(str(r["coverage_days"])) < period_days
        ),
        "uncovered_suppliers": sorted(
            n for n, r in supplier_rows.items() if int(str(r["coverage_days"])) == 0
        ),
    }
    return supplier_rows, supplier_summary


def contract_cells(suppliers: list[Record], contracts: list[Record], loads: list[Record],
                   start: date, end: date) -> dict[str, object]:  # fmt: skip
    """Contract coverage of the period and of accepted loads."""
    overlapping = [r for r in contracts if overlaps_period(r, "starts_on", "ends_on", start, end)]
    live = [r for r in overlapping if r["status"] in LIVE_CONTRACT]
    accepted = paid_loads(loads)
    contracts_by_supplier = grouped_by(contracts, "supplier")
    live_by_supplier = grouped_by(
        [r for r in contracts if r["status"] in LIVE_CONTRACT], "supplier"
    )
    supplier_rows, coverage_summary = _coverage_rows(
        suppliers, live_by_supplier, "starts_on", "ends_on", start, end, "contract_codes"
    )
    accepted_by_supplier = grouped_by(accepted, "supplier")
    for supplier, row in supplier_rows.items():
        own_live = [
            r
            for r in live_by_supplier.get(supplier, [])
            if overlaps_period(r, "starts_on", "ends_on", start, end)
        ]
        own_accepted = accepted_by_supplier.get(supplier, [])
        accepted_ml = total_of(own_accepted, "volume_ml")
        minimum_ml = total_of(own_live, "min_volume_ml")
        maximum_ml = total_of(own_live, "max_volume_ml")
        row.update(
            {
                "accepted_loads": len(own_accepted),
                "accepted_volume_ml": accepted_ml,
                "min_volume_ml": minimum_ml,
                "max_volume_ml": maximum_ml,
                "minimum_attainment_bp": ratio_bp_or_none(accepted_ml, minimum_ml),
                "maximum_use_bp": ratio_bp_or_none(accepted_ml, maximum_ml),
            }
        )
    contract_rows: dict[str, object] = {}
    for contract_row in sorted(live, key=lambda item: str(item["code"])):
        contract_rows[str(contract_row["code"])] = {
            "supplier": str(contract_row["supplier"]),
            "status": str(contract_row["status"]),
            "starts_on": str(contract_row["starts_on"]),
            "ends_on": str(contract_row["ends_on"]),
            "base_price_cents_per_litre": int_field(contract_row, "base_price_cents_per_litre"),
            "base_fat_bp": int_field(contract_row, "base_fat_bp"),
            "base_protein_bp": int_field(contract_row, "base_protein_bp"),
            "fat_premium_bp": int_field(contract_row, "fat_premium_bp"),
            "protein_premium_bp": int_field(contract_row, "protein_premium_bp"),
            "days_in_period": covered_days([contract_row], "starts_on", "ends_on", start, end),
            "days_left_at_period_end": (supplier_day(contract_row, "ends_on") - end).days,
        }
    coverage = load_coverage(
        accepted,
        lambda row: (
            covering_contract(
                contracts_by_supplier.get(str(row["supplier"]), []), str(row["received_on"])
            )
            is not None
        ),
    )
    return {
        "suppliers": len(suppliers),
        "suppliers_by_status": count_by(suppliers, "status"),
        "active_suppliers": sorted(str(r["code"]) for r in suppliers if r["status"] == "active"),
        "contracts_overlapping": len(overlapping),
        "contracts_by_status": count_by(overlapping, "status"),
        "live_contracts": len(live),
        "starts_in_period": sum(
            1 for r in contracts if start <= supplier_day(r, "starts_on") <= end
        ),
        "ends_in_period": sum(1 for r in contracts if start <= supplier_day(r, "ends_on") <= end),
        "period_days": (end - start).days + 1,
        **coverage_summary,
        "base_price_cents_per_litre": distribution(
            int_field(r, "base_price_cents_per_litre") for r in live
        ),
        "days_left_at_period_end": distribution(
            (supplier_day(r, "ends_on") - end).days for r in live
        ),
        "by_supplier": supplier_rows,
        "by_contract": contract_rows,
        **coverage,
    }


def schedule_cells(suppliers: list[Record], schedules: list[Record], contracts: list[Record],
                   loads: list[Record], start: date, end: date) -> dict[str, object]:  # fmt: skip
    """Approved price schedules against contract base prices."""
    overlapping = [
        r for r in schedules if overlaps_period(r, "effective_from", "effective_to", start, end)
    ]
    approved = [r for r in overlapping if r["status"] == "approved"]
    accepted = paid_loads(loads)
    contracts_by_supplier = grouped_by(contracts, "supplier")
    approved_by_supplier = grouped_by(
        [r for r in schedules if r["status"] == "approved"], "supplier"
    )
    supplier_rows, coverage_summary = _coverage_rows(
        suppliers,
        approved_by_supplier,
        "effective_from",
        "effective_to",
        start,
        end,
        "schedule_codes",
    )
    schedule_rows: dict[str, object] = {}
    for row in sorted(approved, key=lambda item: str(item["code"])):
        base_price = int_field(row, "base_price_cents_per_litre")
        seasonal_bp = int_field(row, "seasonal_adjustment_bp")
        adjusted_price = base_price + apply_bp(base_price, seasonal_bp)
        overlap_start = max(start, supplier_day(row, "effective_from"))
        overlap_end = min(end, supplier_day(row, "effective_to"))
        overlapping_contracts = [
            candidate
            for candidate in contracts_by_supplier.get(str(row["supplier"]), [])
            if candidate["status"] in LIVE_CONTRACT
            and overlaps_period(candidate, "starts_on", "ends_on", overlap_start, overlap_end)
        ]
        contract = (
            sorted(overlapping_contracts, key=lambda candidate: str(candidate["starts_on"]))[-1]
            if overlapping_contracts
            else None
        )
        contract_base = (
            int_field(contract, "base_price_cents_per_litre") if contract is not None else None
        )
        schedule_rows[str(row["code"])] = {
            "supplier": str(row["supplier"]),
            "effective_from": str(row["effective_from"]),
            "effective_to": str(row["effective_to"]),
            "base_price_cents_per_litre": base_price,
            "seasonal_adjustment_bp": seasonal_bp,
            "adjusted_price_cents_per_litre": adjusted_price,
            "fat_premium_bp": int_field(row, "fat_premium_bp"),
            "protein_premium_bp": int_field(row, "protein_premium_bp"),
            "days_in_period": covered_days([row], "effective_from", "effective_to", start, end),
            "contract_code": str(contract["code"]) if contract is not None else None,
            "contract_base_cents_per_litre": contract_base,
            "base_variance_cents": base_price - contract_base
            if contract_base is not None
            else None,
            "adjusted_variance_cents": (
                adjusted_price - contract_base if contract_base is not None else None
            ),
        }

    def schedule_covers(load: Record) -> bool:
        received = supplier_day(load, "received_on")
        return any(
            supplier_day(r, "effective_from") <= received <= supplier_day(r, "effective_to")
            for r in approved_by_supplier.get(str(load["supplier"]), [])
        )

    return {
        "schedules_overlapping": len(overlapping),
        "schedules_by_status": count_by(overlapping, "status"),
        "approved_schedules": len(approved),
        **coverage_summary,
        "base_price_cents_per_litre": distribution(
            int_field(r, "base_price_cents_per_litre") for r in approved
        ),
        "seasonal_adjustment_bp": distribution(
            int_field(r, "seasonal_adjustment_bp") for r in approved
        ),
        "by_supplier": supplier_rows,
        "by_schedule": schedule_rows,
        **load_coverage(accepted, schedule_covers),
    }
