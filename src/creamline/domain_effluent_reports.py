"""Effluent reports: consent headroom, water balance, bill variance.

Compliance joins results to their consent in one scan each and
states headroom in basis points of the limit, so a parameter
creeping toward its ceiling is visible before it breaches.
Water reporting shares each use against intake and flags
unaccounted share above a tenth. Bill reporting recomputes
expected cost from contract terms for every bill in the period.
"""

from __future__ import annotations

from collections import defaultdict

from creamline.declarations import Record
from creamline.domain_effluent import BALANCE_USES, expected_bill_cents
from creamline.store_api import Store
from creamline.summaries import count_by, period_report, period_rows, records_by_code
from creamline.units import ratio_bp

UNACCOUNTED_FLAG_BP = 1000


def _int(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _breach(consent: Record, measured: int) -> bool:
    if measured > _int(consent, "limit_max"):
        return True
    limit_min = consent.get("limit_min")
    return limit_min is not None and measured < int(str(limit_min))


def consent_compliance(store: Store, period: str) -> dict[str, object]:
    """Results in a period against consent limits, breaches named."""
    results = period_rows(
        store, "consent_result", "sampled_on", period, only_statuses=("recorded",)
    )
    consents = records_by_code(store, "discharge_consent")
    by_parameter: dict[str, list[dict[str, object]]] = defaultdict(list)
    breaches: list[dict[str, object]] = []
    for result in sorted(results, key=lambda row: str(row["sampled_on"])):
        consent = consents.get(str(result["consent"]))
        if consent is None:
            continue
        measured = _int(result, "measured_value")
        limit = _int(consent, "limit_max")
        row: dict[str, object] = {
            "result": result["code"],
            "sampled_on": result["sampled_on"],
            "measured_value": measured,
            "limit_max": limit,
            "unit": consent["unit"],
            "headroom_bp": ratio_bp(limit - measured, limit) if limit else 0,
            "breach": _breach(consent, measured),
        }
        by_parameter[str(consent["parameter"])].append(row)
        if row["breach"]:
            breaches.append({"parameter": consent["parameter"], **row})
    parameters = [
        {
            "parameter": parameter,
            "results": len(rows),
            "breaches": sum(1 for row in rows if row["breach"]),
            "worst_headroom_bp": min(int(str(row["headroom_bp"])) for row in rows),
            "latest_measured": rows[-1]["measured_value"],
        }
        for parameter, rows in sorted(by_parameter.items())
    ]
    return period_report(
        period,
        results=len(results),
        breach_count=len(breaches),
        breaches=breaches,
        parameters=parameters,
        active_consents=sum(1 for row in consents.values() if row["status"] == "active"),
    )


def water_balance_report(store: Store, period: str) -> dict[str, object]:
    """One period's balance shares plus the recorded trend."""
    balances = [
        row
        for row in store.all_records("water_balance")
        if row["status"] == "recorded" and str(row["period"]) <= period
    ]
    balances.sort(key=lambda row: str(row["period"]))
    current = next((row for row in balances if row["period"] == period), None)
    shares: dict[str, int] = {}
    if current is not None:
        intake = _int(current, "intake_ml")
        shares = {
            field: ratio_bp(_int(current, field), intake) if intake else 0
            for field in (*BALANCE_USES, "unaccounted_ml")
        }
    trend = [
        {
            "period": row["period"],
            "intake_ml": _int(row, "intake_ml"),
            "unaccounted_ml": _int(row, "unaccounted_ml"),
            "unaccounted_bp": ratio_bp(_int(row, "unaccounted_ml"), _int(row, "intake_ml"))
            if _int(row, "intake_ml")
            else 0,
        }
        for row in balances
    ]
    return period_report(
        period,
        recorded=current is not None,
        intake_ml=_int(current, "intake_ml") if current else 0,
        shares_bp=shares,
        unaccounted_flagged=bool(current and shares.get("unaccounted_ml", 0) > UNACCOUNTED_FLAG_BP),
        trend=trend,
    )


def utility_bill_report(store: Store, period: str) -> dict[str, object]:
    """Bills in a period against contract-expected cost."""
    bills = [row for row in store.all_records("utility_bill") if str(row["period"]) == period]
    contracts = records_by_code(store, "energy_contract")
    rows: list[dict[str, object]] = []
    for bill in sorted(bills, key=lambda row: str(row["code"])):
        contract = contracts.get(str(bill["contract"]))
        if contract is None:
            continue
        expected = expected_bill_cents(contract, period, _int(bill, "units"))
        variance = _int(bill, "billed_cents") - expected
        rows.append(
            {
                "bill": bill["code"],
                "contract": bill["contract"],
                "supplier": contract["supplier_name"],
                "utility": contract["utility"],
                "units": _int(bill, "units"),
                "billed_cents": _int(bill, "billed_cents"),
                "expected_cents": expected,
                "variance_cents": variance,
                "variance_bp": ratio_bp(abs(variance), expected) if expected else 0,
                "status": bill["status"],
            }
        )
    return period_report(
        period,
        bills=len(rows),
        bills_by_status=count_by(bills, "status"),
        billed_cents=sum(int(str(row["billed_cents"])) for row in rows),
        expected_cents=sum(int(str(row["expected_cents"])) for row in rows),
        variance_cents=sum(int(str(row["variance_cents"])) for row in rows),
        disputed_cents=sum(
            int(str(row["billed_cents"])) for row in rows if row["status"] == "disputed"
        ),
        register=rows,
    )


def peak_demand_report(store: Store, period: str) -> dict[str, object]:
    """Peak demand by utility: highest peak and peak minutes."""
    peaks = period_rows(store, "demand_peak", "occurred_on", period, only_statuses=("recorded",))
    by_utility: dict[str, list[Record]] = defaultdict(list)
    for row in peaks:
        by_utility[str(row["utility"])].append(row)
    utilities = []
    for utility, rows in sorted(by_utility.items()):
        highest = max(rows, key=lambda row: _int(row, "peak_units"))
        utilities.append(
            {
                "utility": utility,
                "peak_days": len(rows),
                "highest_peak_units": _int(highest, "peak_units"),
                "highest_on": highest["occurred_on"],
                "peak_minutes": sum(_int(row, "duration_minutes") for row in rows),
                "average_peak_units": sum(_int(row, "peak_units") for row in rows) // len(rows),
            }
        )
    return period_report(period, peaks=len(peaks), utilities=utilities)
