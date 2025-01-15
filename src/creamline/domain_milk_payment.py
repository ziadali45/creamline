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

from creamline.declarations import Record, Value
from creamline.domain_suppliers import price_cents_per_litre
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival, require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, period_bounds, weighted_average_bp


def _run_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    if values.get("status") == "void":
        return
    rival = first_rival(
        store,
        "milk_payment_run",
        {"period": values.get("period")},
        existing,
        where=lambda row: row["status"] != "void",
    )
    if rival is not None:
        raise conflict(
            "payment_run_already_exists",
            f"run {rival['code']!r} already pays period {values.get('period')}; "
            "void it before rebuilding",
        )


def _line_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    gross = int(values.get("gross_cents") or 0)
    bonus = int(values.get("bonus_cents") or 0)
    deductions = int(values.get("deductions_cents") or 0)
    net = int(values.get("net_cents") or 0)
    if net != gross + bonus - deductions:
        raise ValidationError(
            "payment_line_unreconciled",
            f"net {net} != gross {gross} + bonus {bonus} - deductions {deductions}",
        )
    if net < 0:
        raise ValidationError(
            "payment_line_negative",
            "deductions exceed gross plus bonus; carry the balance as a "
            "deduction next period instead of a negative payment",
        )
    if existing is None:
        run = store.get("milk_payment_run", str(values.get("run")))
        require_status(run, "draft", "payment_run_not_draft", "lines join a draft run only")
        rival = first_rival(
            store,
            "supplier_payment_line",
            {"run": values.get("run"), "supplier": values.get("supplier")},
            where=lambda row: row["status"] != "void",
        )
        if rival is not None:
            raise conflict(
                "payment_line_duplicate",
                f"line {rival['code']!r} already pays {values.get('supplier')} in this run",
            )


def _deduction_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    if int(values.get("amount_cents") or 0) <= 0:
        raise ValidationError("deduction_amount", "a deduction must charge a positive amount")
    if values.get("status") == "waived" and not str(values.get("evidence") or "").strip():
        raise ValidationError(
            "deduction_waiver_evidence",
            "waiving a deduction needs the evidence field to state why",
        )


def _bonus_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    delivered = int(values.get("delivered_ml") or 0)
    threshold = int(values.get("threshold_ml") or 0)
    rate = int(values.get("rate_cents_per_litre") or 0)
    earned = int(values.get("earned_cents") or 0)
    expected = (delivered * rate + 500) // 1000 if delivered >= threshold else 0
    if earned != expected:
        raise ValidationError(
            "volume_bonus_unreconciled",
            f"earned {earned} != {expected} for {delivered}ml against a "
            f"{threshold}ml threshold at {rate}c/litre",
        )


def _advice_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    issued = date_of(values.get("issued_on"))
    acknowledged = date_of(values.get("acknowledged_on"))
    if issued and acknowledged and acknowledged < issued:
        raise ValidationError(
            "advice_acknowledged_before_issue",
            f"acknowledged {acknowledged} before the advice was issued {issued}",
        )
    if values.get("status") == "disputed" and not str(values.get("dispute_reason") or "").strip():
        raise ValidationError(
            "advice_dispute_reason", "a disputed advice must state the dispute reason"
        )
    if existing is None:
        line = store.get("supplier_payment_line", str(values.get("line")))
        run = store.get("milk_payment_run", str(line["run"]))
        require_status(
            run,
            ("approved", "paid"),
            "payment_run_not_approved",
            "advices issue only once the run is approved",
        )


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


register("milk_payment_run", validate=_run_validate)
register("supplier_payment_line", validate=_line_validate)
register("quality_deduction", validate=_deduction_validate)
register("volume_bonus", validate=_bonus_validate)
register("payment_advice", validate=_advice_validate)
