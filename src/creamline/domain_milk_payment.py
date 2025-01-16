"""Milk payment: monthly runs priced by composition, deductions, bonuses.

A payment run is built, never typed in: accepted and processed loads
in the period are priced load by load under the contract covering
each load's date (fat and protein premiums included), assessed
quality deductions for the period are charged, earned volume bonuses
are credited, and one line per supplier must reconcile exactly
(gross + bonus - deductions = net) or the build refuses. A load with
no covering contract refuses the whole build by name rather than
being silently valued at zero. Reads are batched: one intake scan,
one contract scan, one deduction scan, grouped in memory.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_suppliers import price_cents_per_litre
from creamline.errors import ValidationError
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import period_bounds, weighted_average_bp


def _covering_contract(contracts: list[Record], on: str) -> Record | None:
    covering = [
        row
        for row in contracts
        if row["status"] in ("approved", "active")
        and str(row["starts_on"]) <= on <= str(row["ends_on"])
    ]
    covering.sort(key=lambda row: str(row["starts_on"]))
    return covering[-1] if covering else None


def build_payment_run(
    store: Store, period: str, actor: str, run_on: date | None = None
) -> dict[str, object]:
    """Build the draft payment run for a period in one transaction.

    Every accepted/processed load received in the period is priced
    at its covering contract's composition price, rounded half up
    per load to exact cents. Assessed deductions for the period are
    charged and marked applied; earned bonuses for the period are
    credited and marked paid. Refuses, naming the loads, when any
    payable load has no covering contract.
    """
    period_bounds(period)
    loads = [
        row
        for row in store.all_records("milk_intake")
        if row["status"] in ("accepted", "processed") and str(row["received_on"]).startswith(period)
    ]
    if not loads:
        raise ValidationError(
            "payment_run_empty", f"no accepted loads received in {period} to pay for"
        )
    contracts_by_supplier: dict[str, list[Record]] = {}
    for row in store.all_records("contract"):
        contracts_by_supplier.setdefault(str(row["supplier"]), []).append(row)
    priced: dict[str, list[tuple[Record, int]]] = {}
    unpriced: list[str] = []
    for load in loads:
        contract = _covering_contract(
            contracts_by_supplier.get(str(load["supplier"]), []), str(load["received_on"])
        )
        if contract is None:
            unpriced.append(str(load["code"]))
            continue
        per_litre = price_cents_per_litre(
            contract, int(load["fat_bp"] or 0), int(load["protein_bp"] or 0)
        )
        value = (int(load["volume_ml"] or 0) * per_litre + 500) // 1000
        priced.setdefault(str(load["supplier"]), []).append((load, value))
    if unpriced:
        raise ValidationError(
            "payment_run_unpriced_loads",
            f"loads {', '.join(sorted(unpriced))} have no covering contract; "
            "approve a contract or reject the loads before paying",
        )
    deductions_by_supplier: dict[str, list[Record]] = {}
    for deduction in store.all_records(
        "quality_deduction", filters={"period": period, "status": "assessed"}
    ):
        deductions_by_supplier.setdefault(str(deduction["supplier"]), []).append(deduction)
    bonuses_by_supplier: dict[str, list[Record]] = {}
    for bonus in store.all_records("volume_bonus", filters={"period": period, "status": "earned"}):
        bonuses_by_supplier.setdefault(str(bonus["supplier"]), []).append(bonus)
    code, suffix = f"pay-{period}", 2
    while store.find("milk_payment_run", code) is not None:
        code, suffix = f"pay-{period}-{suffix}", suffix + 1
    lines: list[dict[str, object]] = []
    with store.transaction():
        run = store.create(
            "milk_payment_run",
            code,
            {"period": period, "run_on": (run_on or date.today()).isoformat()},
            actor,
        )
        total = 0
        for supplier in sorted(priced):
            entries = priced[supplier]
            volume = sum(int(load["volume_ml"] or 0) for load, _ in entries)
            gross = sum(value for _, value in entries)
            charged = deductions_by_supplier.get(supplier, [])
            deductions = sum(int(row["amount_cents"] or 0) for row in charged)
            credited = bonuses_by_supplier.get(supplier, [])
            bonus_cents = sum(int(row["earned_cents"] or 0) for row in credited)
            if deductions > gross + bonus_cents:
                raise ValidationError(
                    "payment_line_negative",
                    f"deductions {deductions} exceed gross {gross} plus bonus "
                    f"{bonus_cents} for {supplier}; waive or split the deduction "
                    "instead of paying a negative line",
                )
            line = store.create(
                "supplier_payment_line",
                f"{code}-{supplier}",
                {
                    "run": code,
                    "supplier": supplier,
                    "loads": len(entries),
                    "volume_ml": volume,
                    "weighted_fat_bp": weighted_average_bp(
                        [
                            (int(load["volume_ml"] or 0), int(load["fat_bp"] or 0))
                            for load, _ in entries
                        ]
                    ),
                    "weighted_protein_bp": weighted_average_bp(
                        [
                            (int(load["volume_ml"] or 0), int(load["protein_bp"] or 0))
                            for load, _ in entries
                        ]
                    ),
                    "gross_cents": gross,
                    "deductions_cents": deductions,
                    "bonus_cents": bonus_cents,
                    "net_cents": gross + bonus_cents - deductions,
                },
                actor,
            )
            total += gross + bonus_cents - deductions
            lines.append(pick(line, "code", "supplier", "loads", "volume_ml", "net_cents"))
            for deduction in charged:
                store.adjust(
                    "quality_deduction",
                    str(deduction["code"]),
                    {"status": "applied"},
                    actor,
                    "deduction_applied",
                    f"charged in {code}",
                )
            for earned_bonus in credited:
                store.adjust(
                    "volume_bonus",
                    str(earned_bonus["code"]),
                    {"status": "paid"},
                    actor,
                    "bonus_paid",
                    f"credited in {code}",
                )
        store.adjust(
            "milk_payment_run",
            code,
            {
                "total_cents": total,
                "supplier_count": len(priced),
                "load_count": len(loads),
            },
            actor,
            "payment_run_built",
            f"{len(loads)} loads, {len(priced)} suppliers",
        )
    return {
        "run": run["code"],
        "period": period,
        "status": "draft",
        "total_cents": total,
        "supplier_count": len(priced),
        "load_count": len(loads),
        "lines": lines,
    }
