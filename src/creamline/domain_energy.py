"""Energy contracts and contract-priced utility cost.

Split from operations at the energy seam: supply contracts for
meters, their overlap rule, and the monthly cost report that
prices recorded utility readings against covering contracts.
Operations keeps equipment, CIP, maintenance, and shifts.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, period_bounds, weighted_average_bp


def _contract_overlap(store: Store, candidate: Record) -> None:
    starts, ends = date_of(candidate["starts_on"]), date_of(candidate["ends_on"])
    rivals = [
        row
        for row in store.all_records("energy_contract", filters={"status": "active"})
        if row["code"] != candidate["code"]
        and row["utility"] == candidate["utility"]
        and row["meter_reference"] == candidate["meter_reference"]
    ]
    for row in rivals:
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


class PriceBucket:
    """Contract-pricing tally for one utility; one home for the shape."""

    def __init__(self) -> None:
        self.quantity = 0
        self.priced_quantity = 0
        self.unpriced_quantity = 0
        self.ambiguous_quantity = 0
        self.recorded_cost_cents = 0
        self.usage_milli_cents = 0
        self.priced_recorded_cents = 0
        self.unpriced_readings: list[str] = []
        self.renewable_pairs: list[tuple[int, int]] = []

    @property
    def usage_cost_cents(self) -> int:
        """Milli-cents summed, rounded half up to cents once."""
        return (self.usage_milli_cents + 500) // 1000


def live_contracts(store: Store) -> list[Record]:
    """Contracts that can price a reading: active or expired, never draft."""
    return [r for r in store.all_records("energy_contract") if r["status"] in ("active", "expired")]


def price_readings(readings: list[Record], contracts: list[Record]) -> dict[str, PriceBucket]:
    """Price consumption readings against the one covering contract.

    Readings carry no meter, so two covering contracts make a
    reading ambiguous and it is listed unpriced rather than guessed.
    """
    buckets: dict[str, PriceBucket] = {}
    for row in readings:
        bucket = buckets.setdefault(str(row["utility"]), PriceBucket())
        quantity = int(row["quantity"] or 0)
        bucket.quantity += quantity
        bucket.recorded_cost_cents += int(row["cost_cents"] or 0)
        day = str(row["reading_on"])
        covering = [
            contract
            for contract in contracts
            if contract["utility"] == row["utility"]
            and str(contract["starts_on"]) <= day <= str(contract["ends_on"])
        ]
        if len(covering) == 1:
            contract = covering[0]
            bucket.priced_quantity += quantity
            bucket.usage_milli_cents += quantity * int(contract["unit_price_milli_cents"] or 0)
            bucket.priced_recorded_cents += int(row["cost_cents"] or 0)
            if quantity:
                bucket.renewable_pairs.append((quantity, int(contract["renewable_bp"] or 0)))
        else:
            if len(covering) > 1:
                bucket.ambiguous_quantity += quantity
            else:
                bucket.unpriced_quantity += quantity
            bucket.unpriced_readings.append(str(row["code"]))
    return buckets


def _standing_row(
    contract: Record, period_start: date, period_end: date
) -> dict[str, object] | None:
    starts = max(date_of(contract["starts_on"]) or period_start, period_start)
    ends = min(date_of(contract["ends_on"]) or period_end, period_end)
    if ends < starts:
        return None
    days = (ends - starts).days + 1
    return {
        **pick(contract, "code", "supplier_name", "meter_reference", "utility"),
        **pick(contract, "status", "ends_on", "renewable_bp"),
        "days_in_period": days,
        "standing_charge_cents": days * int(contract["standing_charge_cents_per_day"] or 0),
    }


def standing_charge_rows(
    contracts: list[Record], period: str
) -> tuple[list[dict[str, object]], int]:
    """Standing charge per contract for its days overlapping the period."""
    period_start, period_end = period_bounds(period)
    rows = [
        row
        for contract in sorted(contracts, key=lambda row: str(row["code"]))
        if (row := _standing_row(contract, period_start, period_end)) is not None
    ]
    return rows, sum(int(str(row["standing_charge_cents"])) for row in rows)


def energy_cost(store: Store, period: str) -> dict[str, object]:
    """Contract-priced utility cost for a YYYY-MM period.

    Each recorded reading is priced by the one live or expired
    contract covering its utility on its date (``price_readings``);
    standing charges accrue per contract day overlapping the period.
    Recorded reading costs ride alongside so the variance against
    invoices is visible.
    """
    period_start, period_end = period_bounds(period)
    contracts = live_contracts(store)
    readings = [
        row
        for row in store.all_records("utility_reading", filters={"status": "recorded"})
        if period_start.isoformat() <= str(row["reading_on"]) <= period_end.isoformat()
    ]
    buckets = price_readings(readings, contracts)
    utilities = {
        utility: {
            "quantity": bucket.quantity,
            "priced_quantity": bucket.priced_quantity,
            "unpriced_quantity": bucket.unpriced_quantity,
            "ambiguous_quantity": bucket.ambiguous_quantity,
            "recorded_cost_cents": bucket.recorded_cost_cents,
            "usage_cost_cents": bucket.usage_cost_cents,
        }
        for utility, bucket in sorted(buckets.items())
    }
    contract_rows, standing_total = standing_charge_rows(contracts, period)
    usage_total = sum(row["usage_cost_cents"] for row in utilities.values())
    priced_recorded = sum(bucket.priced_recorded_cents for bucket in buckets.values())
    renewable_pairs = [pair for bucket in buckets.values() for pair in bucket.renewable_pairs]
    horizon = date.fromordinal(period_end.toordinal() + 90).isoformat()
    return {
        "period": period,
        "from": period_start.isoformat(),
        "to": period_end.isoformat(),
        "utilities": utilities,
        "contracts": contract_rows,
        "unpriced_readings": sorted(
            code for bucket in buckets.values() for code in bucket.unpriced_readings
        ),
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
    validate=_energy_contract_validate,
    before_transition=_energy_contract_before_transition,
)
