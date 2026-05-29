"""Input expiry flow: culture and rennet lots through a period.

Storage analytics states expiry risk at period end and culture
analytics states propagation multiplication. Neither states the
input lot flow itself: what was received, what expired, what
was dosed, and what remains at risk, each dated by its own
recorded date. Doses and remaining millilitres are as they
stand at report time, labelled as held, never dressed as
period-end balances the records cannot reconstruct.

Expired lots whose expiry fell in the period are the wastage
cohort; active lots expiring within thirty days after period
end are the at-risk cohort. No lot price, viability assay, or
rennet dose record exists: those figures are ``None``.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_input_sections import culture_cells, rennet_cells, wastage_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import period_bounds, previous_period

_INPUT_EXPIRY_BASIS = {
    "cultures": "lots received or expiring in the period; doses "
    "held as they stand, dose use from recorded culture doses",
    "rennet": "lots received or expiring in the period; remaining "
    "millilitres as they stand, strength weighted per 1000 IMCU",
    "wastage": "expired-status lots whose expiry date fell in the "
    "period, with doses and millilitres still held on them",
    "at_risk": "active lots expiring on or before thirty days "
    "after period end, overdue active lots included",
    "previous": "the same received, expiring, and dosed derivations "
    "over the previous period; deltas current less previous",
}

_INPUT_EXPIRY_GAPS = {
    "lot_price_cents": None,
    "viability_assay": None,
    "rennet_dose_records": None,
    "period_end_dose_balance": None,
}


def _headline(
    cultures: list[Record],
    rennet: list[Record],
    doses: list[Record],
    period: str,
) -> dict[str, int]:
    """Received, expiring, and dosed counts for one period."""
    return {
        "cultures_received": len(in_period(cultures, "received_on", period)),
        "cultures_expiring": len(in_period(cultures, "expires_on", period)),
        "rennet_received": len(in_period(rennet, "received_on", period)),
        "rennet_expiring": len(in_period(rennet, "expires_on", period)),
        "doses_used": sum(
            int(row["doses"] or 0)
            for row in in_period(doses, "dosed_on", period)
            if row["status"] == "recorded"
        ),
    }


def input_expiry_report(store: Store, period: str) -> dict[str, object]:
    """Culture and rennet receipt, expiry, use, and wastage flow."""
    input_expiry_start, input_expiry_end = period_bounds(period)
    cultures = store.all_records("starter_culture")
    rennet = store.all_records("rennet_lot")
    doses = store.all_records("culture_dose")
    period_doses = [
        row for row in in_period(doses, "dosed_on", period) if row["status"] == "recorded"
    ]
    headline = _headline(cultures, rennet, doses, period)
    previous = _headline(cultures, rennet, doses, previous_period(period))
    input_previous = previous_section(period, previous,
        doses_used_delta=headline["doses_used"] - previous["doses_used"],
        cultures_received_delta=headline["cultures_received"] - previous["cultures_received"],
    )  # fmt: skip
    input_sections: dict[str, object] = {
        "cultures": culture_cells(
            cultures,
            in_period(cultures, "received_on", period),
            in_period(cultures, "expires_on", period),
            period_doses,
            input_expiry_end,
        ),
        "rennet": rennet_cells(
            rennet,
            in_period(rennet, "received_on", period),
            in_period(rennet, "expires_on", period),
            input_expiry_end,
        ),
        "wastage": wastage_cells(cultures, rennet, input_expiry_start, input_expiry_end),
        "previous": input_previous,
    }
    return analytics_report(
        period, _INPUT_EXPIRY_BASIS, input_sections, gaps=dict(_INPUT_EXPIRY_GAPS)
    )
