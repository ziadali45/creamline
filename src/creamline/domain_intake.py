"""Intake domain rules: acceptance limits and load valuation.

Acceptance is decided at the received -> accepted transition from
the recorded measurements: an active supplier, temperature at or
below 6.000 C, a negative antibiotic screen, somatic cell count at
or below 400,000 cells/ml, bacterial count at or below 100,000
cfu/ml, and measured fat and protein. Every failed limit is named
in one refusal so the load can be retested or rejected with full
information. Rejection requires a rejection notice on file first.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_suppliers import active_contract, price_cents_per_litre
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import merged_summary, records_by_code
from creamline.units import date_of, period_bounds, weighted_average_bp

MAX_TEMPERATURE_MDEG = 6000
MAX_SOMATIC_CELL = 400_000
MAX_BACTERIAL = 100_000


def acceptance_failures(
    store: Store, record: Record, suppliers: dict[str, Record] | None = None
) -> list[str]:
    failures: list[str] = []
    supplier = (
        suppliers.get(str(record["supplier"]))
        if suppliers is not None
        else store.find("supplier", str(record["supplier"]))
    )
    if supplier is None or supplier["status"] != "active":
        failures.append(f"supplier {record['supplier']!r} is not active")
    temperature = int(record["temperature_mdeg"] or 0)
    if temperature > MAX_TEMPERATURE_MDEG:
        failures.append(f"temperature {temperature} mdeg exceeds {MAX_TEMPERATURE_MDEG} mdeg")
    if record["antibiotic"] != "negative":
        failures.append(f"antibiotic screen is {record['antibiotic']}, not negative")
    somatic = int(record["somatic_cell_count"] or 0)
    if somatic > MAX_SOMATIC_CELL:
        failures.append(f"somatic cell count {somatic} exceeds {MAX_SOMATIC_CELL}")
    bacterial = int(record["bacterial_count"] or 0)
    if bacterial > MAX_BACTERIAL:
        failures.append(f"bacterial count {bacterial} exceeds {MAX_BACTERIAL}")
    if not int(record["fat_bp"] or 0) or not int(record["protein_bp"] or 0):
        failures.append("fat and protein must both be measured before acceptance")
    return failures


def _intake_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "accepted":
        failures = acceptance_failures(store, record)
        if failures:
            raise conflict(
                "intake_not_acceptable",
                f"intake {record['code']!r} cannot be accepted: " + "; ".join(failures),
            )
    if target == "rejected":
        notices = store.all_records("rejection_notice", filters={"intake": str(record["code"])})
        if not notices:
            raise conflict(
                "rejection_notice_required",
                f"intake {record['code']!r} needs a rejection notice before it can be rejected",
            )


def load_value_cents(store: Store, record: Record) -> dict[str, object]:
    """Exact payment value of a load under its covering contract."""
    received = date_of(record["received_on"])
    if received is None:
        raise ValidationError("invalid_date", "intake has no received_on date")
    contract = active_contract(store, str(record["supplier"]), received)
    if contract is None:
        raise ValidationError(
            "no_contract",
            f"supplier {record['supplier']!r} has no approved/active contract covering {received}",
        )
    price = price_cents_per_litre(
        contract, int(record["fat_bp"] or 0), int(record["protein_bp"] or 0)
    )
    volume_ml = int(record["volume_ml"] or 0)
    # cents = litres * price, half-up on the millilitre remainder.
    value = (volume_ml * price + 500) // 1000
    return {
        "intake": record["code"],
        "supplier": record["supplier"],
        "contract": contract["code"],
        "volume_ml": volume_ml,
        "price_cents_per_litre": price,
        "value_cents": value,
    }


def intake_summary(store: Store) -> dict[str, object]:
    rows = store.all_records("milk_intake")
    by_status: dict[str, dict[str, int]] = {}
    for row in rows:
        bucket = by_status.setdefault(str(row["status"]), {"loads": 0, "volume_ml": 0})
        bucket["loads"] += 1
        bucket["volume_ml"] += int(row["volume_ml"] or 0)
    accepted = [row for row in rows if row["status"] in ("accepted", "processed")]
    summary: dict[str, object] = {
        "by_status": by_status,
        "total_loads": len(rows),
        "accepted_volume_ml": sum(int(row["volume_ml"] or 0) for row in accepted),
    }
    if accepted:
        summary["weighted_fat_bp"] = weighted_average_bp(
            [(int(row["volume_ml"] or 0), int(row["fat_bp"] or 0)) for row in accepted]
        )
        summary["weighted_protein_bp"] = weighted_average_bp(
            [(int(row["volume_ml"] or 0), int(row["protein_bp"] or 0)) for row in accepted]
        )
    return summary


def quality_report(store: Store) -> dict[str, object]:
    rows = store.all_records("milk_intake")
    suppliers = records_by_code(store, "supplier")
    flagged = []
    for row in rows:
        failures = acceptance_failures(store, row, suppliers)
        if failures and row["status"] == "received":
            flagged.append({"code": row["code"], "failures": failures})
    tests = store.all_records("intake_test")
    return merged_summary(
        store,
        {
            "received_loads_flagged": flagged,
            "flagged_count": len(flagged),
            "tests_failed": sum(1 for row in tests if not row["passed"]),
            "limits": {
                "max_temperature_mdeg": MAX_TEMPERATURE_MDEG,
                "max_somatic_cell_count": MAX_SOMATIC_CELL,
                "max_bacterial_count": MAX_BACTERIAL,
            },
        },
        tests="intake_test",
    )


def supplier_statement(store: Store, supplier_code: str, period: str) -> dict[str, object]:
    """One supplier's milk statement for a YYYY-MM period.

    Accepted and processed loads are priced under their covering
    contract exactly as load valuation does; a load with no
    covering contract is listed unpriced rather than silently
    valued at zero. Rejected loads are counted, never paid.
    """
    supplier = store.get("supplier", supplier_code)
    period_bounds(period)
    loads = [
        row
        for row in store.all_records("milk_intake", filters={"supplier": supplier_code})
        if str(row["received_on"]).startswith(period)
    ]
    priced: list[dict[str, object]] = []
    unpriced: list[str] = []
    for row in [load for load in loads if load["status"] in ("accepted", "processed")]:
        try:
            priced.append(load_value_cents(store, row))
        except ValidationError:
            unpriced.append(str(row["code"]))
    accepted = [row for row in loads if row["status"] in ("accepted", "processed")]
    rejected = [row for row in loads if row["status"] in ("rejected", "archived")]
    statement: dict[str, object] = {
        "supplier": supplier["code"],
        "period": period,
        "loads": priced,
        "unpriced_loads": unpriced,
        "accepted_loads": len(accepted),
        "accepted_volume_ml": sum(int(row["volume_ml"] or 0) for row in accepted),
        "rejected_loads": len(rejected),
        "rejected_volume_ml": sum(int(row["volume_ml"] or 0) for row in rejected),
        "total_value_cents": sum(int(str(row["value_cents"])) for row in priced),
    }
    if accepted:
        statement["weighted_fat_bp"] = weighted_average_bp(
            [(int(row["volume_ml"] or 0), int(row["fat_bp"] or 0)) for row in accepted]
        )
        statement["weighted_protein_bp"] = weighted_average_bp(
            [(int(row["volume_ml"] or 0), int(row["protein_bp"] or 0)) for row in accepted]
        )
    return statement


register("milk_intake", before_transition=_intake_transition)
