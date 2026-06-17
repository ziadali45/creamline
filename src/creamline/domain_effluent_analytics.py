"""Effluent analytics: consent headroom trend, coverage, discharge load.

Consent results join their discharge consent in one scan each; a
result whose consent row is missing is named, never dropped, and an
active consent with no result in the period is named as a coverage
gap (no sampling-frequency field exists, so coverage states sampled
days against calendar days rather than an invented expectation).
Trend splits the period at its calendar midpoint. Discharge load is
concentration times volume in exact integer micrograms, reported as
grams (milli-kilograms); a day with no concentration for a parameter
contributes no load and is counted, never treated as zero-strength
proof. Milk processed is completed vat batches started in the period
(``completed_batch_totals``); intake accepted/processed rides beside
it because the two denominators answer different questions.
"""

from __future__ import annotations

from datetime import date, timedelta
from itertools import pairwise

from creamline.declarations import Record
from creamline.domain_effluent import consent_breach, consent_headroom_bp
from creamline.domain_environment import effluent_breaches
from creamline.domain_vats import completed_batch_totals
from creamline.store_api import Store
from creamline.summaries import (
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sorted_codes,
)
from creamline.units import date_of, int_field, mean_of, per_of, period_bounds, ratio_bp

LOAD_FIELDS = {
    "bod": "bod_mg_per_litre",
    "cod": "cod_mg_per_litre",
    "suspended_solids": "suspended_solids_mg_per_litre",
}


def _days(effluent_start: date, effluent_end: date) -> list[date]:
    return [
        effluent_start + timedelta(days=offset)
        for offset in range((effluent_end - effluent_start).days + 1)
    ]


def _coverage(sampled: set[date], effluent_start: date, effluent_end: date) -> dict[str, object]:
    """Sampled-day coverage and the longest unsampled stretch, edges included."""
    ordered = sorted(sampled)
    edges = [effluent_start - timedelta(days=1), *ordered, effluent_end + timedelta(days=1)]
    gaps = [(later - earlier).days - 1 for earlier, later in pairwise(edges)]
    missing = [day.isoformat() for day in _days(effluent_start, effluent_end) if day not in sampled]
    row: dict[str, object] = {
        "sampled_days": len(ordered),
        "period_days": (effluent_end - effluent_start).days + 1,
    }
    row.update(coverage_bp=ratio_bp(len(ordered), (effluent_end - effluent_start).days + 1))
    row.update(days_without_sample=missing, longest_unsampled_stretch_days=max(gaps, default=0))
    return row


def _worst(rows: list[Record], consent: Record) -> dict[str, object] | None:
    """The result furthest past its limit, named; None when nothing breached."""
    breached = [row for row in rows if consent_breach(consent, int_field(row, "measured_value"))]
    if not breached:
        return None
    limit_max, limit_min = int_field(consent, "limit_max"), consent.get("limit_min")

    def excess(row: Record) -> int:
        measured = int_field(row, "measured_value")
        if measured > limit_max:
            return measured - limit_max
        return int(str(limit_min)) - measured if limit_min is not None else 0

    worst = max(breached, key=lambda row: (excess(row), str(row["code"])))
    measured = int_field(worst, "measured_value")
    row: dict[str, object] = {"result": worst["code"], "sampled_on": worst["sampled_on"]}
    row.update(measured_value=measured, excess=excess(worst))
    row["excess_bp"] = ratio_bp(excess(worst), limit_max) if limit_max else None
    row["side"] = "above_max" if measured > limit_max else "below_min"
    return row


def _parameter_row(
    consent: Record, rows: list[Record], effluent_start: date, effluent_end: date
) -> dict[str, object]:
    """One consent's period: centre, headroom, exceedances, trend, coverage."""
    values = [int_field(row, "measured_value") for row in rows]
    limit_max = int_field(consent, "limit_max")
    midpoint = effluent_start + timedelta(days=((effluent_end - effluent_start).days + 1) // 2)
    halves = [
        [
            int_field(row, "measured_value")
            for row in rows
            if str(row["sampled_on"]) < midpoint.isoformat()
        ],
        [
            int_field(row, "measured_value")
            for row in rows
            if str(row["sampled_on"]) >= midpoint.isoformat()
        ],
    ]
    means = [mean_of(half) for half in halves]
    delta = means[1] - means[0] if means[0] is not None and means[1] is not None else None
    sampled = {day for row in rows if (day := date_of(row["sampled_on"])) is not None}
    stats = distribution(values)
    row: dict[str, object] = {"parameter": consent["parameter"], "consent": consent["code"]}
    row.update(unit=consent["unit"], consent_status=consent["status"], limit_max=limit_max)
    row.update(limit_min=consent.get("limit_min"), samples=len(rows))
    row.update(
        mean=stats["mean"], median=stats["median"], minimum=stats["min"], maximum=stats["max"]
    )
    row["headroom_bp"] = consent_headroom_bp(limit_max, int(str(stats["max"]))) if values else None
    row["mean_headroom_bp"] = (
        consent_headroom_bp(limit_max, int(str(stats["mean"]))) if values else None
    )
    row["exceedances"] = sum(1 for value in values if consent_breach(consent, value))
    row["exceedance_share_bp"] = ratio_bp_or_none(int(str(row["exceedances"])), len(rows))
    row.update(worst_exceedance=_worst(rows, consent), first_half_samples=len(halves[0]))
    row.update(second_half_samples=len(halves[1]), first_half_mean=means[0])
    row.update(second_half_mean=means[1], trend_delta=delta)
    row["trend_delta_bp"] = ratio_bp(delta, means[0]) if delta is not None and means[0] else None
    row["coverage"] = _coverage(sampled, effluent_start, effluent_end)
    row["valid_from"], row["valid_to"] = consent["valid_from"], consent["valid_to"]
    return row


def _load_row(parameter: str, field: str, days: list[Record]) -> dict[str, object]:
    """Exact load for one concentration parameter over measured days only."""
    measured = [row for row in days if row.get(field) is not None]
    micrograms = sum(int_field(row, "volume_ml") * int_field(row, field) for row in measured)
    volume = sum(int_field(row, "volume_ml") for row in measured)
    row: dict[str, object] = {"parameter": parameter, "measured_days": len(measured)}
    row.update(unmeasured_days=len(days) - len(measured), measured_volume_ml=volume)
    row.update(load_grams=micrograms // 1_000_000, load_kg_x1000=micrograms // 1_000_000)
    row["load_kg"] = micrograms // 1_000_000_000
    row["volume_weighted_mean_mg_per_litre"] = per_of(micrograms, volume)
    return row


def consent_headroom_report(store: Store, period: str) -> dict[str, object]:
    """Consent headroom, trend, coverage, discharge volume and load.

    Per consent (parameter, limit, unit as declared): samples in the
    period, mean/median/min/max, headroom of the maximum and of the
    mean in bp of the ceiling, exceedances with the worst named,
    first-half versus second-half mean delta in units and bp, and
    sampled-day coverage with every unsampled day named. Discharge
    volume totals recorded effluent_discharge days and divides by
    milk in completed batches; loads state bod/cod/solids from daily
    concentrations, while ammonia and pH carry no load (no discharge
    field for ammonia, pH is a band not a mass) and say so.
    """
    effluent_start, effluent_end = period_bounds(period)
    consents = records_by_code(store, "discharge_consent")
    results = period_rows(
        store, "consent_result", "sampled_on", period, only_statuses=("recorded",)
    )
    joined = [row for row in results if str(row["consent"]) in consents]
    orphans = sorted_codes(results, lambda row: str(row["consent"]) not in consents)
    by_consent = grouped_by(joined, "consent")
    parameters = [
        _parameter_row(
            consents[code],
            sorted(rows, key=lambda r: str(r["sampled_on"])),
            effluent_start,
            effluent_end,
        )
        for code, rows in sorted(by_consent.items())
    ]
    sampled_consents = set(by_consent)
    unsampled = [
        {"consent": code, "parameter": row["parameter"], "status": row["status"]}
        for code, row in sorted(consents.items())
        if code not in sampled_consents
        and row["status"] == "active"
        and str(row["valid_from"]) <= effluent_end.isoformat()
        and str(row["valid_to"]) >= effluent_start.isoformat()
    ]
    days = period_rows(
        store, "effluent_discharge", "discharged_on", period, only_statuses=("recorded",)
    )
    volume = sum(int_field(row, "volume_ml") for row in days)
    peak = max(days, key=lambda row: (int_field(row, "volume_ml"), str(row["code"])), default=None)
    discharge_days = {day for row in days if (day := date_of(row["discharged_on"])) is not None}
    production = completed_batch_totals(store, period)
    milk_ml = int(str(production["milk_ml"]))
    intake_ml = sum(
        int_field(row, "volume_ml")
        for row in period_rows(store, "milk_intake", "received_on", period)
        if row["status"] in ("accepted", "processed")
    )
    samples = period_rows(
        store, "effluent_sample", "sampled_on", period, only_statuses=("recorded",)
    )
    discharge: dict[str, object] = {"discharge_days": len(days), "total_volume_ml": volume}
    discharge.update(mean_daily_ml=per_of(volume, len(days)))
    discharge["peak_day"] = (
        {
            "discharge": peak["code"],
            "discharged_on": peak["discharged_on"],
            "volume_ml": int_field(peak, "volume_ml"),
        }
        if peak
        else None
    )
    discharge["days_without_discharge"] = [
        day.isoformat() for day in _days(effluent_start, effluent_end) if day not in discharge_days
    ]
    discharge.update(milk_processed_ml=milk_ml, milk_intake_accepted_ml=intake_ml)
    discharge["ml_per_1000l_milk_processed"] = per_of(volume, milk_ml, 1_000_000)
    discharge["ml_per_1000l_milk_intake"] = per_of(volume, intake_ml, 1_000_000)
    discharge["production"] = production
    effluent_figures: dict[str, object] = {"parameters": parameters, "results": len(results)}
    effluent_figures.update(orphan_results=orphans, active_consents_without_samples=unsampled)
    effluent_figures["exceedances"] = sum(int(str(row["exceedances"])) for row in parameters)
    effluent_figures.update(discharge=discharge)
    effluent_figures["loads"] = [
        _load_row(name, field, days) for name, field in LOAD_FIELDS.items()
    ]
    effluent_figures["sample_register"] = {
        "samples": len(samples),
        "discharge_ml": sum(int_field(row, "discharge_ml") for row in samples),
        "breach_samples": sum(1 for row in samples if effluent_breaches(row)),
        "basis": "legacy effluent_sample bands (BOD/COD/pH constants), beside consent results",
    }
    effluent_figures["gaps"] = [
        "discharge_consent has no sampling-frequency field; coverage is sampled "
        "days against calendar days, no expected count is invented",
        "effluent_discharge has no ammonia field, so ammonia load is not derivable; "
        "pH is a band and carries no mass load",
        "consent_result carries no discharge volume, so load derives from daily "
        "effluent_discharge concentrations, not from consent samples",
        "vat_batch has no completed_on; milk processed uses completed batches "
        "started in the period, intake accepted/processed stated beside it",
    ]
    return period_report(period, **effluent_figures)
