"""Energy contracts and contract-priced utility cost.

Split from operations at the energy seam: supply contracts for
meters, their overlap rule, and the monthly cost report that
prices recorded utility readings against covering contracts.
Operations keeps equipment, CIP, maintenance, and shifts.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.units import date_of, period_bounds, weighted_average_bp

if TYPE_CHECKING:
    from creamline.store import Store


def _contract_overlap(store: Store, candidate: Record) -> None:
    starts, ends = date_of(candidate["starts_on"]), date_of(candidate["ends_on"])
    for row in store.all_records("energy_contract", filters={"status": "active"}):
        if row["code"] == candidate["code"]:
            continue
        if row["utility"] != candidate["utility"]:
            continue
        if row["meter_reference"] != candidate["meter_reference"]:
            continue
        other_starts, other_ends = date_of(row["starts_on"]), date_of(row["ends_on"])
        if (
            starts
            and ends
            and other_starts
            and other_ends
            and starts <= other_ends
            and other_starts <= ends
        ):
            raise conflict(
                "energy_contract_overlap",
                f"active contract {row['code']!r} already covers meter "
                f"{candidate['meter_reference']!r} ({candidate['utility']}) "
                f"from {other_starts} to {other_ends}",
            )


def _energy_contract_validate(store: Store, values: Record, existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError("contract_window", f"contract ends {ends} before it starts {starts}")
    if existing is not None and existing["status"] == "active":
        _contract_overlap(store, {**existing, **values})


def _energy_contract_before_transition(
    store: Store, record: Record, target: str, actor: str
) -> None:
    if target == "active":
        _contract_overlap(store, record)


def energy_cost(store: Store, period: str) -> dict[str, object]:
    """Contract-priced utility cost for a YYYY-MM period.

    Each recorded reading is priced by the one live or expired
    contract covering its utility on its date; readings carry no
    meter, so two covering contracts make a reading ambiguous
    and it is listed unpriced rather than guessed. Draft and
    terminated contracts price nothing. Usage is quantity times
    milli-cents, summed per utility and rounded half up to
    cents once; standing charges accrue per contract day
    overlapping the period. Recorded reading costs are reported
    alongside so the variance against invoices is visible.
    """
    period_start, period_end = period_bounds(period)
    contracts = [
        row
        for row in store.all_records("energy_contract")
        if row["status"] in ("active", "expired")
    ]
    buckets: dict[str, dict[str, int]] = {}
    unpriced_readings: list[str] = []
    renewable_pairs: list[tuple[int, int]] = []
    priced_recorded = 0
    for row in store.all_records("utility_reading", filters={"status": "recorded"}):
        reading_on = date_of(row["reading_on"])
        if reading_on is None or not period_start <= reading_on <= period_end:
            continue
        bucket = buckets.setdefault(
            str(row["utility"]),
            {
                "quantity": 0,
                "priced_quantity": 0,
                "unpriced_quantity": 0,
                "ambiguous_quantity": 0,
                "recorded_cost_cents": 0,
                "usage_milli_cents": 0,
            },
        )
        quantity = int(row["quantity"] or 0)
        bucket["quantity"] += quantity
        bucket["recorded_cost_cents"] += int(row["cost_cents"] or 0)
        covering = [
            contract
            for contract in contracts
            if contract["utility"] == row["utility"]
            and str(contract["starts_on"]) <= reading_on.isoformat()
            and reading_on.isoformat() <= str(contract["ends_on"])
        ]
        if len(covering) == 1:
            contract = covering[0]
            bucket["priced_quantity"] += quantity
            bucket["usage_milli_cents"] += quantity * int(contract["unit_price_milli_cents"] or 0)
            priced_recorded += int(row["cost_cents"] or 0)
            if quantity:
                renewable_pairs.append((quantity, int(contract["renewable_bp"] or 0)))
        elif len(covering) > 1:
            bucket["ambiguous_quantity"] += quantity
            unpriced_readings.append(str(row["code"]))
        else:
            bucket["unpriced_quantity"] += quantity
            unpriced_readings.append(str(row["code"]))
    utilities: dict[str, dict[str, int]] = {}
    for utility in sorted(buckets):
        bucket = buckets[utility]
        utilities[utility] = {
            "quantity": bucket["quantity"],
            "priced_quantity": bucket["priced_quantity"],
            "unpriced_quantity": bucket["unpriced_quantity"],
            "ambiguous_quantity": bucket["ambiguous_quantity"],
            "recorded_cost_cents": bucket["recorded_cost_cents"],
            "usage_cost_cents": (bucket["usage_milli_cents"] + 500) // 1000,
        }
    contract_rows: list[dict[str, object]] = []
    standing_total = 0
    for contract in sorted(contracts, key=lambda row: str(row["code"])):
        starts = max(date_of(contract["starts_on"]) or period_start, period_start)
        ends = min(date_of(contract["ends_on"]) or period_end, period_end)
        if ends < starts:
            continue
        days = (ends - starts).days + 1
        standing = days * int(contract["standing_charge_cents_per_day"] or 0)
        standing_total += standing
        contract_rows.append(
            {
                "code": contract["code"],
                "supplier_name": contract["supplier_name"],
                "meter_reference": contract["meter_reference"],
                "utility": contract["utility"],
                "status": contract["status"],
                "ends_on": contract["ends_on"],
                "days_in_period": days,
                "standing_charge_cents": standing,
                "renewable_bp": contract["renewable_bp"],
            }
        )
    usage_total = sum(row["usage_cost_cents"] for row in utilities.values())
    horizon = date.fromordinal(period_end.toordinal() + 90).isoformat()
    return {
        "period": period,
        "from": period_start.isoformat(),
        "to": period_end.isoformat(),
        "utilities": utilities,
        "contracts": contract_rows,
        "unpriced_readings": sorted(unpriced_readings),
        "expiring_within_90_days": [
            str(row["code"])
            for row in contracts
            if row["status"] == "active"
            and period_end.isoformat() <= str(row["ends_on"]) <= horizon
        ],
        "usage_cost_cents": usage_total,
        "standing_charge_cents": standing_total,
        "estimated_total_cents": usage_total + standing_total,
        "recorded_cost_cents": sum(row["recorded_cost_cents"] for row in utilities.values()),
        "priced_recorded_cost_cents": priced_recorded,
        "variance_cents": usage_total - priced_recorded,
        "renewable_bp_priced": (weighted_average_bp(renewable_pairs) if renewable_pairs else None),
    }


register(
    "energy_contract",
    Hooks(
        validate=_energy_contract_validate,
        before_transition=_energy_contract_before_transition,
    ),
)
