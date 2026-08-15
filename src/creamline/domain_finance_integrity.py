"""Finance integrity: credit notes, payment plans, instalments, journals, and dunning agreed.

Existing reports state each cohort alone; none agrees the whole
period across parents and children, live and closed states,
group concentration, and dated movement. Unrecorded figures
stay None in gaps rather than reading as zero.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_finance_agreement import btransaction_cells, dnotice_cells, jentry_cells
from creamline.domain_finance_sections import cnote_cells, pinstalment_cells, pplan_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import grouped_by, in_period, ratio_bp_or_none, total_of
from creamline.units import int_field, period_bounds, previous_period

_FINANCE_BASIS = {
    "cohort": "dated cohorts in period; undated cohorts stated whole beside them",
    "credit_note": "period by issued_on, grouped by reason, sums of amount_cents",
    "payment_plan": "period by first_due_on, grouped by invoice, sums of "
    "total_cents, instalments, interval_days",
    "plan_instalment": "period by due_on, grouped by plan, sums of sequence, "
    "amount_cents, paid_cents",
    "journal_entry": "period by posted_on, grouped by source, sums of version",
    "dunning_notice": "period by sent_on, grouped by channel, sums of level, fee_cents",
    "bank_transaction": "period by booked_on, grouped by description, sums of amount_cents",
    "plan_instalment_agreement": "plan_instalment grouped by plan against every "
    "payment_plan; childless parents named",
    "previous": "headline cohorts derived the same way over the previous period",
    "gaps": "bank_fee_cents, collection_cost_cents, fx_gain_cents, "
    "audit_fee_cents None; no record carries them",
}

_FINANCE_GAPS = {
    "bank_fee_cents": None, "collection_cost_cents": None, "fx_gain_cents": None,
    "audit_fee_cents": None,
}  # fmt: skip


def _finance_headline(rows: dict[str, list[Record]], period: str) -> dict[str, int]:
    credit_note = rows["credit_note"]
    payment_plan = rows["payment_plan"]
    plan_instalment = rows["plan_instalment"]
    journal_entry = rows["journal_entry"]
    dunning_notice = rows["dunning_notice"]
    bank_transaction = rows["bank_transaction"]
    return {
        "credit_note_count": len(in_period(credit_note, "issued_on", period)),
        "credit_note_amount_cents": sum(
            int_field(r, "amount_cents") for r in in_period(credit_note, "issued_on", period)
        ),
        "payment_plan_count": len(in_period(payment_plan, "first_due_on", period)),
        "payment_plan_total_cents": sum(
            int_field(r, "total_cents") for r in in_period(payment_plan, "first_due_on", period)
        ),
        "plan_instalment_count": len(in_period(plan_instalment, "due_on", period)),
        "plan_instalment_sequence": sum(
            int_field(r, "sequence") for r in in_period(plan_instalment, "due_on", period)
        ),
        "journal_entry_count": len(in_period(journal_entry, "posted_on", period)),
        "journal_entry_version": sum(
            int_field(r, "version") for r in in_period(journal_entry, "posted_on", period)
        ),
        "dunning_notice_count": len(in_period(dunning_notice, "sent_on", period)),
        "dunning_notice_level": sum(
            int_field(r, "level") for r in in_period(dunning_notice, "sent_on", period)
        ),
        "bank_transaction_count": len(in_period(bank_transaction, "booked_on", period)),
        "bank_transaction_amount_cents": sum(
            int_field(r, "amount_cents") for r in in_period(bank_transaction, "booked_on", period)
        ),
    }


def _plan_instalment_agreement(
    payment_plan: list[Record], plan_instalment: list[Record]
) -> dict[str, object]:
    plan_instalment_by_parent = grouped_by(plan_instalment, "plan")
    payment_plan_codes = sorted(str(r["code"]) for r in payment_plan)
    plan_instalment_with = sorted(c for c in payment_plan_codes if c in plan_instalment_by_parent)
    plan_instalment_without = sorted(
        c for c in payment_plan_codes if c not in plan_instalment_by_parent
    )
    plan_instalment_cover = ratio_bp_or_none(len(plan_instalment_with), len(payment_plan_codes))
    plan_instalment_amt_by = {
        c: total_of(plan_instalment_by_parent.get(c, []), "amount_cents")
        for c in payment_plan_codes
    }
    plan_instalment_n_by = {
        c: len(plan_instalment_by_parent.get(c, [])) for c in payment_plan_codes
    }
    plan_instalment_amt_total = total_of(plan_instalment, "amount_cents")
    return {
        "payment_plan_count": len(payment_plan), "plan_instalment_count": len(plan_instalment),
        "payment_plan_with_plan_instalment": plan_instalment_with,
        "payment_plan_without_plan_instalment": plan_instalment_without,
        "payment_plan_cover_bp": plan_instalment_cover,
        "plan_instalment_amount_cents_total": plan_instalment_amt_total,
        "plan_instalment_per_payment_plan": plan_instalment_n_by,
        "plan_instalment_amount_cents_per_payment_plan": plan_instalment_amt_by,
    }  # fmt: skip


def finance_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Finance integrity: credit notes, payment plans, instalments, journals, and dunning agreed."""
    finance_start, finance_end = period_bounds(period)
    credit_note = store.all_records("credit_note")
    payment_plan = store.all_records("payment_plan")
    plan_instalment = store.all_records("plan_instalment")
    journal_entry = store.all_records("journal_entry")
    dunning_notice = store.all_records("dunning_notice")
    bank_transaction = store.all_records("bank_transaction")
    finance_cohorts = {
        "credit_note": credit_note, "payment_plan": payment_plan,
        "plan_instalment": plan_instalment, "journal_entry": journal_entry,
        "dunning_notice": dunning_notice, "bank_transaction": bank_transaction,
    }  # fmt: skip
    finance_headline_now = _finance_headline(finance_cohorts, period)
    finance_previous = _finance_headline(finance_cohorts, previous_period(period))
    credit_note_section = cnote_cells(credit_note, finance_start, finance_end)
    payment_plan_section = pplan_cells(payment_plan, finance_start, finance_end)
    plan_instalment_section = pinstalment_cells(plan_instalment, finance_start, finance_end)
    journal_entry_section = jentry_cells(journal_entry, finance_start, finance_end)
    dunning_notice_section = dnotice_cells(dunning_notice, finance_start, finance_end)
    bank_transaction_section = btransaction_cells(bank_transaction, finance_start, finance_end)
    finance_sections: dict[str, object] = {
        "credit_note": credit_note_section,
        "payment_plan": payment_plan_section,
        "plan_instalment": plan_instalment_section,
        "journal_entry": journal_entry_section,
        "dunning_notice": dunning_notice_section,
        "bank_transaction": bank_transaction_section,
        "plan_instalment_agreement": _plan_instalment_agreement(payment_plan, plan_instalment),
        "cycle": {
            "credit_note_period_count": credit_note_section["cnote_period_count"],
            "payment_plan_period_count": payment_plan_section["pplan_period_count"],
            "plan_instalment_period_count": plan_instalment_section["pinstalment_period_count"],
            "journal_entry_period_count": journal_entry_section["jentry_period_count"],
            "dunning_notice_period_count": dunning_notice_section["dnotice_period_count"],
            "bank_transaction_period_count": bank_transaction_section["btransaction_period_count"],
        },
        "previous": previous_section(
            period,
            finance_previous,
            credit_note_count_delta=finance_headline_now["credit_note_count"]
            - finance_previous["credit_note_count"],
        ),
    }
    return analytics_report(period, _FINANCE_BASIS, finance_sections, gaps=dict(_FINANCE_GAPS))
