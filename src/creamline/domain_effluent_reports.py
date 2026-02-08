"""Effluent reports: consent headroom, water balance, bill variance.

Compliance joins results to their consent in one scan each and
states headroom in basis points of the limit, so a parameter
creeping toward its ceiling is visible before it breaches.
Water reporting shares each use against intake and flags
unaccounted share above a tenth. Bill reporting recomputes
expected cost from contract terms for every bill in the period.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_effluent import (
    BALANCE_USES,
    consent_breach,
    consent_headroom_bp,
    expected_bill_cents,
)
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    count_where,
    grouped_by,
    period_report,
    period_rows,
    records_by_code,
)
from creamline.units import int_field, ratio_bp

UNACCOUNTED_FLAG_BP = 1000


def _result_row(result: Record, consent: Record) -> dict[str, object]:
    measured, limit = int_field(result, "measured_value"), int_field(consent, "limit_max")
    return {
        "parameter": consent["parameter"],
        "result": result["code"],
        "sampled_on": result["sampled_on"],
        "measured_value": measured,
        "limit_max": limit,
        "unit": consent["unit"],
        "headroom_bp": consent_headroom_bp(limit, measured),
        "breach": consent_breach(consent, measured),
    }


def consent_compliance(store: Store, period: str) -> dict[str, object]:
    """Results in a period against consent limits, breaches named."""
    results = period_rows(
        store, "consent_result", "sampled_on", period, only_statuses=("recorded",)
    )
    consents = records_by_code(store, "discharge_consent")
    rows = [
        _result_row(result, consent)
        for result in sorted(results, key=lambda row: str(row["sampled_on"]))
        if (consent := consents.get(str(result["consent"]))) is not None
    ]
    by_parameter = {
        parameter: [row for row in rows if row["parameter"] == parameter]
        for parameter in sorted({str(row["parameter"]) for row in rows})
    }
    parameters = [
        {
            "parameter": parameter,
            "results": len(group),
            "breaches": sum(1 for row in group if row["breach"]),
            "worst_headroom_bp": min(int(str(row["headroom_bp"])) for row in group),
            "latest_measured": group[-1]["measured_value"],
        }
        for parameter, group in by_parameter.items()
    ]
    breaches = [{k: v for k, v in row.items()} for row in rows if row["breach"]]
    consent_compliance_figures: dict[str, object] = {
        "results": len(results),
        "breach_count": len(breaches),
        "breaches": breaches,
        "parameters": parameters,
        "active_consents": count_where(consents.values(), "status", "active"),
    }
    return period_report(period, **consent_compliance_figures)


def water_balance_report(store: Store, period: str) -> dict[str, object]:
    """One period's balance shares plus the recorded trend."""
    balances = sorted(
        (
            row
            for row in store.all_records("water_balance")
            if row["status"] == "recorded" and str(row["period"]) <= period
        ),
        key=lambda row: str(row["period"]),
    )
    current = next((row for row in balances if row["period"] == period), None)
    intake = int_field(current, "intake_ml") if current else 0
    shares = (
        {
            field: ratio_bp(int_field(current, field), intake) if intake else 0
            for field in (*BALANCE_USES, "unaccounted_ml")
        }
        if current is not None
        else {}
    )
    trend = [
        {
            "period": row["period"],
            "intake_ml": int_field(row, "intake_ml"),
            "unaccounted_ml": int_field(row, "unaccounted_ml"),
            "unaccounted_bp": ratio_bp(
                int_field(row, "unaccounted_ml"), int_field(row, "intake_ml")
            )
            if int_field(row, "intake_ml")
            else 0,
        }
        for row in balances
    ]
    water_balance_report_figures: dict[str, object] = {
        "recorded": current is not None,
        "intake_ml": intake,
        "shares_bp": shares,
        "unaccounted_flagged": bool(
            current and shares.get("unaccounted_ml", 0) > UNACCOUNTED_FLAG_BP
        ),
        "trend": trend,
    }
    return period_report(period, **water_balance_report_figures)


def _bill_row(bill: Record, contract: Record, period: str) -> dict[str, object]:
    expected = expected_bill_cents(contract, period, int_field(bill, "units"))
    variance = int_field(bill, "billed_cents") - expected
    return {
        "bill": bill["code"],
        "contract": bill["contract"],
        "supplier": contract["supplier_name"],
        "utility": contract["utility"],
        "units": int_field(bill, "units"),
        "billed_cents": int_field(bill, "billed_cents"),
        "expected_cents": expected,
        "variance_cents": variance,
        "variance_bp": ratio_bp(abs(variance), expected) if expected else 0,
        "status": bill["status"],
    }


def utility_bill_report(store: Store, period: str) -> dict[str, object]:
    """Bills in a period against contract-expected cost."""
    bills = [row for row in store.all_records("utility_bill") if str(row["period"]) == period]
    contracts = records_by_code(store, "energy_contract")
    rows = [
        _bill_row(bill, contract, period)
        for bill in sorted(bills, key=lambda row: str(row["code"]))
        if (contract := contracts.get(str(bill["contract"]))) is not None
    ]
    utility_bill_report_figures: dict[str, object] = {
        "bills": len(rows),
        "bills_by_status": count_by(bills, "status"),
        "billed_cents": sum(int(str(row["billed_cents"])) for row in rows),
        "expected_cents": sum(int(str(row["expected_cents"])) for row in rows),
        "variance_cents": sum(int(str(row["variance_cents"])) for row in rows),
        "disputed_cents": sum(
            int(str(row["billed_cents"])) for row in rows if row["status"] == "disputed"
        ),
        "register": rows,
    }
    return period_report(period, **utility_bill_report_figures)


def _peak_row(utility: str, rows: list[Record]) -> dict[str, object]:
    highest = max(rows, key=lambda row: int_field(row, "peak_units"))
    return {
        "utility": utility,
        "peak_days": len(rows),
        "highest_peak_units": int_field(highest, "peak_units"),
        "highest_on": highest["occurred_on"],
        "peak_minutes": sum(int_field(row, "duration_minutes") for row in rows),
        "average_peak_units": sum(int_field(row, "peak_units") for row in rows) // len(rows),
    }


def peak_demand_report(store: Store, period: str) -> dict[str, object]:
    """Peak demand by utility: highest peak and peak minutes."""
    peaks = period_rows(store, "demand_peak", "occurred_on", period, only_statuses=("recorded",))
    utilities = [_peak_row(u, rows) for u, rows in sorted(grouped_by(peaks, "utility").items())]
    return period_report(period, peaks=len(peaks), utilities=utilities)
