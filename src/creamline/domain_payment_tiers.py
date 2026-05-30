"""Payment-tier analytics: what composition premiums actually earn.

Cohort: paid (accepted/processed) loads received in the period,
priced load by load under the covering contract exactly as a
payment run prices them (half-up per load), resolved from one
batched contract scan. There is no stored tier table: tiers are
derived bands of earned premium -- fat/protein over the contract
base times the contract premium rates, bp of base price -- and
composition at or below base earns nothing and is never
penalised, so ``base_only`` is the floor tier, stated as such.
Base value reprices each load at the bare base price with the
same per-load rounding; premium cents are value minus base
value, so the two always reconcile. Effective price is
value x 1000 // volume_ml, floored cents per litre.

Commitment (contract min/max volume) is judged only for
contracts covering the whole period; a part-period contract is
named unjudged rather than prorated by an invented rule. Gaps as
``None`` with basis: contracts carry no quality-penalty rate
(assessed deductions live in the payment reports) and no
transport rate, so neither is netted against premium here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_intake import priced_load
from creamline.domain_suppliers import (
    covering_contract,
    load_volume_ml,
    paid_loads,
    premium_bp,
    price_cents_per_litre,
)
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    codes_where,
    distribution,
    grouped_by,
    period_rows,
    ratio_bp_or_none,
    share_of,
    sorted_codes,
)
from creamline.units import per_of, period_bounds, previous_period, ratio_bp

_BANDS = ((0, 0, "base_only"), (1, 99, "premium_1_99bp"), (100, 299, "premium_100_299bp"),
          (300, None, "premium_300bp_plus"))  # fmt: skip


@dataclass(frozen=True)
class _Entry:
    load: Record
    contract: Record
    price: int
    value: int
    base_value: int
    earned_bp: int
    fat_over: int
    protein_over: int

    @property
    def volume(self) -> int:
        return int(self.load["volume_ml"] or 0)

    @property
    def premium(self) -> int:
        return self.value - self.base_value


_TIER_BASIS = {
    "tiers": "derived earned-premium bands; no stored tier table exists",
    "below_base": "composition at or below contract base earns no premium, never a penalty",
    "commitment": "min/max judged only for contracts covering the whole period",
    "quality_penalty_cents": "no contract penalty rate; deductions are payment figures",
    "transport_cost_cents": "no transport rate is recorded on a contract or load",
}


def _entries(store: Store, period: str) -> tuple[list[Record], list[_Entry], list[Record]]:
    paid = paid_loads(period_rows(store, "milk_intake", "received_on", period))
    contracts = grouped_by(store.all_records("contract"), "supplier")
    entries, unpriced = [], []
    for load in paid:
        contract = covering_contract(
            contracts.get(str(load["supplier"]), []), str(load["received_on"])
        )
        if contract is None:
            unpriced.append(load)
            continue
        priced = priced_load(load, contract)
        fat, protein = int(load["fat_bp"] or 0), int(load["protein_bp"] or 0)
        base = int(contract["base_price_cents_per_litre"] or 0)
        entries.append(_Entry(
            load=load, contract=contract,
            price=int(str(priced["price_cents_per_litre"])),
            value=int(str(priced["value_cents"])),
            base_value=(int(load["volume_ml"] or 0) * base + 500) // 1000,
            earned_bp=premium_bp(contract, fat, protein),
            fat_over=max(0, fat - int(contract["base_fat_bp"] or 0)),
            protein_over=max(0, protein - int(contract["base_protein_bp"] or 0)),
        ))  # fmt: skip
    return paid, entries, unpriced


def _cell(entries: list[_Entry], total_value: int) -> dict[str, object]:
    volume, value = sum(e.volume for e in entries), sum(e.value for e in entries)
    return {"loads": len(entries), "volume_ml": volume, "value_cents": value,
            "premium_cents": sum(e.premium for e in entries),
            "value_share_bp": ratio_bp_or_none(value, total_value),
            "effective_cents_per_litre": per_of(value, volume, 1000)}  # fmt: skip


def _grouped(entries: list[_Entry], key: str, total: int) -> list[dict[str, object]]:
    groups: dict[str, list[_Entry]] = {}
    for entry in entries:
        groups.setdefault(str(entry.load[key]), []).append(entry)
    rows = [{key: name, **_cell(group, total)} for name, group in groups.items()]
    return sorted(rows, key=lambda row: (-int(str(row["value_cents"])), str(row[key])))


def _bands(entries: list[_Entry], total: int) -> dict[str, object]:
    return {
        name: _cell(
            [e for e in entries if low <= e.earned_bp and (high is None or e.earned_bp <= high)],
            total,
        )
        for low, high, name in _BANDS
    }


def _composition(entries: list[_Entry]) -> dict[str, object]:
    def earning(over: str, rate: str) -> list[_Entry]:
        return [e for e in entries if getattr(e, over) > 0 and int(e.contract[rate] or 0) > 0]

    fat, protein = (
        earning("fat_over", "fat_premium_bp"),
        earning("protein_over", "protein_premium_bp"),
    )
    both = {id(e) for e in fat} & {id(e) for e in protein}
    return {
        "fat_earning_loads": len(fat),
        "protein_earning_loads": len(protein),
        "both_earning_loads": len(both),
        "neither_earning_loads": len(entries) - len({id(e) for e in fat + protein}),
        "fat_below_base_loads": sum(
            1 for e in entries if int(e.load["fat_bp"] or 0) < int(e.contract["base_fat_bp"] or 0)
        ),
        "protein_below_base_loads": sum(
            1
            for e in entries
            if int(e.load["protein_bp"] or 0) < int(e.contract["base_protein_bp"] or 0)
        ),
        "fat_over_bp": distribution(e.fat_over for e in entries),
        "protein_over_bp": distribution(e.protein_over for e in entries),
        "earned_premium_bp": distribution(e.earned_bp for e in entries),
    }


def _contract_row(
    code: str, group: list[_Entry], total: int, payment_tiers_start: date, payment_tiers_end: date
) -> dict[str, object]:
    contract, volume = group[0].contract, sum(e.volume for e in group)
    whole = (
        str(contract["starts_on"]) <= payment_tiers_start.isoformat()
        and str(contract["ends_on"]) >= payment_tiers_end.isoformat()
    )
    minimum, maximum = int(contract["min_volume_ml"] or 0), int(contract["max_volume_ml"] or 0)
    return {
        "contract": code,
        "supplier": contract["supplier"],
        "status": contract["status"],
        **_cell(group, total),
        "covers_whole_period": whole,
        "min_volume_ml": minimum or None,
        "max_volume_ml": maximum or None,
        "below_min_shortfall_ml": max(0, minimum - volume) if whole and minimum else None,
        "above_max_excess_ml": max(0, volume - maximum) if whole and maximum else None,
        "max_utilisation_bp": ratio_bp_or_none(volume, maximum) if whole and maximum else None,
    }


def _contracts(
    store: Store,
    entries: list[_Entry],
    total: int,
    payment_tiers_start: date,
    payment_tiers_end: date,
) -> dict[str, object]:
    groups: dict[str, list[_Entry]] = {}
    for entry in entries:
        groups.setdefault(str(entry.contract["code"]), []).append(entry)
    rows = [
        _contract_row(code, groups[code], total, payment_tiers_start, payment_tiers_end)
        for code in sorted(groups)
    ]
    horizon = (payment_tiers_end + timedelta(days=30)).isoformat()
    expiring = [
        {
            "contract": code,
            "ends_on": groups[code][0].contract["ends_on"],
            "volume_ml": sum(e.volume for e in groups[code]),
            "value_cents": sum(e.value for e in groups[code]),
        }
        for code in sorted(groups)
        if payment_tiers_end.isoformat() < str(groups[code][0].contract["ends_on"]) <= horizon
    ]
    overlapping = [
        r
        for r in store.all_records("contract")
        if str(r["starts_on"]) <= payment_tiers_end.isoformat()
        and str(r["ends_on"]) >= payment_tiers_start.isoformat()
    ]
    return {
        "by_contract": rows,
        "expiring_within_30d_after_period": expiring,
        "overlapping_without_priced_loads": codes_where(
            [r for r in overlapping if r["status"] in ("approved", "active")],
            lambda r: str(r["code"]) not in groups,
        ),
        "draft_overlapping": codes_where(overlapping, lambda r: r["status"] == "draft"),
    }


def _scenario(entries: list[_Entry], fat_delta: int, protein_delta: int) -> int:
    """Exact repriced delta if every load's composition moved by the delta."""
    total = 0
    for entry in entries:
        price = price_cents_per_litre(
            entry.contract,
            int(entry.load["fat_bp"] or 0) + fat_delta,
            int(entry.load["protein_bp"] or 0) + protein_delta,
        )
        total += (entry.volume * price + 500) // 1000 - entry.value
    return total


def _head(entries: list[_Entry]) -> dict[str, object]:
    value, premium = sum(e.value for e in entries), sum(e.premium for e in entries)
    volume = sum(e.volume for e in entries)
    return {
        "value_cents": value,
        "base_value_cents": sum(e.base_value for e in entries),
        "premium_cents": premium,
        "premium_share_bp": ratio_bp_or_none(premium, value),
        "premium_cents_per_1000l": per_of(premium, volume, 1_000_000),
        "effective_cents_per_litre": per_of(value, volume, 1000),
        "price_cents_per_litre": distribution(e.price for e in entries),
    }


def payment_tier_report(store: Store, period: str) -> dict[str, object]:
    """Earned premium tiers over paid loads received in a period."""
    payment_tiers_start, payment_tiers_end = period_bounds(period)
    paid, entries, unpriced = _entries(store, period)
    _prev_paid, previous, _prev_unpriced = _entries(store, previous_period(period))
    head, prev_head = _head(entries), _head(previous)
    total = int(str(head["value_cents"]))
    suppliers = _grouped(entries, "supplier", total)
    prices = [e.price for e in entries]
    tier_sections: dict[str, object] = {
        "paid_loads": len(paid),
        "paid_volume_ml": load_volume_ml(paid),
        "priced_loads": len(entries),
        "priced_volume_ml": sum(e.volume for e in entries),
        "priced_coverage_bp": share_of(entries, paid),
        "unpriced_loads": sorted_codes(unpriced),
        "unpriced_volume_ml": load_volume_ml(unpriced),
        "unpriced_suppliers": sorted({str(r["supplier"]) for r in unpriced}),
        "tiers": _bands(entries, total),
        "composition": _composition(entries),
        "by_supplier": suppliers,
        "top_supplier_share_bp": suppliers[0]["value_share_bp"] if suppliers else None,
        "top_three_supplier_share_bp": ratio_bp_or_none(
            sum(int(str(r["value_cents"])) for r in suppliers[:3]), total
        ),
        "cheapest_loads": sorted(
            str(e.load["code"]) for e in entries if prices and e.price == min(prices)
        ),
        "priciest_loads": sorted(
            str(e.load["code"]) for e in entries if prices and e.price == max(prices)
        ),
        "price_spread_cents_per_litre": (max(prices) - min(prices)) if prices else None,
        "plus_100bp_fat_delta_cents": _scenario(entries, 100, 0),
        "plus_100bp_protein_delta_cents": _scenario(entries, 0, 100),
        "contracts": _contracts(store, entries, total, payment_tiers_start, payment_tiers_end),
        "value_vs_previous": {
            "current": total,
            "previous": prev_head["value_cents"],
            "delta": total - int(str(prev_head["value_cents"])),
            "delta_bp": ratio_bp(
                total - int(str(prev_head["value_cents"])), int(str(prev_head["value_cents"]))
            )
            if prev_head["value_cents"]
            else None,
            "premium_share_bp": head["premium_share_bp"],
            "previous_premium_share_bp": prev_head["premium_share_bp"],
        },
        "quality_penalty_cents": None,
        "transport_cost_cents": None,
    }
    return analytics_report(period, _TIER_BASIS, {**head, **tier_sections})
