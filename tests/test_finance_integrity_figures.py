"""Finance integrity exact figures."""

from __future__ import annotations

from conftest import SeedStore, section
from test_finance_integrity import _finance_scenario

from creamline.domain_finance_integrity import finance_integrity_report


def test_finance_integrity_figures(seeded: SeedStore) -> None:
    _finance_scenario(seeded)
    report = finance_integrity_report(seeded, "2026-06")
    assert report["period"] == "2026-06"
    credit_note_section = section(report, "credit_note")
    assert credit_note_section["cnote_all_count"] == 9
    # fmt: off
    assert credit_note_section["cnote_amount_cents_distribution"] == {
        'count': 6, 'max': 3000, 'mean': 2166, 'median': 2000, 'min': 1000,
        'total': 13000,
    }
    # fmt: on
    assert credit_note_section["cnote_amount_cents_total"] == 13000
    assert credit_note_section["cnote_by_status"] == {"draft": 1, "issued": 2, "void": 3}
    # fmt: off
    assert credit_note_section["cnote_closed_codes"] == [
        'credit-note-1', 'credit-note-5', 'credit-note-7',
    ]
    # fmt: on
    assert credit_note_section["cnote_closed_count"] == 3
    assert credit_note_section["cnote_distinct_reason"] == 5
    payment_plan_section = section(report, "payment_plan")
    assert payment_plan_section["pplan_all_count"] == 9
    assert payment_plan_section["pplan_by_status"] == {"active": 1, "cancelled": 2, "defaulted": 3}
    # fmt: off
    assert payment_plan_section["pplan_closed_codes"] == [
        'payment-plan-1', 'payment-plan-2', 'payment-plan-4', 'payment-plan-5',
        'payment-plan-7',
    ]
    # fmt: on
    assert payment_plan_section["pplan_closed_count"] == 5
    assert payment_plan_section["pplan_distinct_invoice"] == 3
    assert payment_plan_section["pplan_earliest"] == "2026-06-02"
    # fmt: off
    assert payment_plan_section["pplan_instalments_distribution"] == {
        'count': 6, 'max': 3, 'mean': 3, 'median': 3, 'min': 3, 'total': 18,
    }
    # fmt: on
    plan_instalment_section = section(report, "plan_instalment")
    assert plan_instalment_section["pinstalment_all_count"] == 9
    # fmt: off
    assert plan_instalment_section["pinstalment_amount_cents_distribution"] == {
        'count': 6, 'max': 14000, 'mean': 12333, 'median': 12000, 'min': 10000,
        'total': 74000,
    }
    # fmt: on
    assert plan_instalment_section["pinstalment_amount_cents_per_sequence_bp"] == 56923077
    assert plan_instalment_section["pinstalment_amount_cents_total"] == 74000
    assert plan_instalment_section["pinstalment_by_status"] == {"due": 1, "missed": 3, "waived": 2}
    # fmt: off
    assert plan_instalment_section["pinstalment_closed_codes"] == [
        'plan-instalment-2', 'plan-instalment-5',
    ]
    # fmt: on
    assert plan_instalment_section["pinstalment_closed_count"] == 2
    journal_entry_section = section(report, "journal_entry")
    assert journal_entry_section["jentry_all_count"] == 9
    assert journal_entry_section["jentry_by_status"] == {"approved": 2, "draft": 1, "void": 3}
    # fmt: off
    assert journal_entry_section["jentry_closed_codes"] == [
        'journal-entry-1', 'journal-entry-5', 'journal-entry-7',
    ]
    # fmt: on
    assert journal_entry_section["jentry_closed_count"] == 3
    assert journal_entry_section["jentry_distinct_source"] == 5
    assert journal_entry_section["jentry_earliest"] == "2026-06-02"
    # fmt: off
    assert journal_entry_section["jentry_lag_distribution"] == {
        'count': 6, 'max': 0, 'mean': 0, 'median': 0, 'min': 0, 'total': 0,
    }
    # fmt: on
    dunning_notice_section = section(report, "dunning_notice")
    assert dunning_notice_section["dnotice_all_count"] == 9
    assert dunning_notice_section["dnotice_by_status"] == {"acknowledged": 3, "sent": 3, "void": 3}
    # fmt: off
    assert dunning_notice_section["dnotice_closed_codes"] == [
        'dunning-notice-1', 'dunning-notice-5', 'dunning-notice-7',
    ]
    # fmt: on
    assert dunning_notice_section["dnotice_closed_count"] == 3
    assert dunning_notice_section["dnotice_distinct_channel"] == 3
    assert dunning_notice_section["dnotice_earliest"] == "2026-06-01"
    # fmt: off
    assert dunning_notice_section["dnotice_fee_cents_distribution"] == {
        'count': 9, 'max': 1000, 'mean': 500, 'median': 500, 'min': 0, 'total': 4500,
    }
    # fmt: on
    bank_transaction_section = section(report, "bank_transaction")
    assert bank_transaction_section["btransaction_all_count"] == 9
    # fmt: off
    assert bank_transaction_section["btransaction_amount_cents_distribution"] == {
        'count': 6, 'max': 21000, 'mean': 18500, 'median': 18000, 'min': 15000,
        'total': 111000,
    }
    # fmt: on
    assert bank_transaction_section["btransaction_amount_cents_total"] == 111000
    assert bank_transaction_section["btransaction_by_status"] == {"unmatched": 6}
    assert bank_transaction_section["btransaction_closed_codes"] == []
    assert bank_transaction_section["btransaction_closed_count"] == 0
    assert bank_transaction_section["btransaction_distinct_description"] == 6
    assert bank_transaction_section["btransaction_earliest"] == "2026-06-02"
    plan_instalment_agree = section(report, "plan_instalment_agreement")
    assert plan_instalment_agree["payment_plan_count"] == 9
    assert plan_instalment_agree["payment_plan_cover_bp"] == 10000
    # fmt: off
    assert plan_instalment_agree["payment_plan_with_plan_instalment"] == [
        'payment-plan-0', 'payment-plan-1', 'payment-plan-2', 'payment-plan-3',
        'payment-plan-4', 'payment-plan-5', 'payment-plan-6', 'payment-plan-7',
        'payment-plan-8',
    ]
    # fmt: on
    assert plan_instalment_agree["payment_plan_without_plan_instalment"] == []
    # fmt: off
    assert plan_instalment_agree["plan_instalment_amount_cents_per_payment_plan"] == {
        'payment-plan-0': 10000, 'payment-plan-1': 12000, 'payment-plan-2': 14000,
        'payment-plan-3': 10000, 'payment-plan-4': 12000, 'payment-plan-5': 14000,
        'payment-plan-6': 10000, 'payment-plan-7': 12000, 'payment-plan-8': 14000,
    }
    # fmt: on
    assert plan_instalment_agree["plan_instalment_amount_cents_total"] == 108000
    assert plan_instalment_agree["plan_instalment_count"] == 9
    cycle_section = section(report, "cycle")
    assert cycle_section["bank_transaction_period_count"] == 6
    assert cycle_section["credit_note_period_count"] == 6
    assert cycle_section["dunning_notice_period_count"] == 9
    assert cycle_section["journal_entry_period_count"] == 6
    assert cycle_section["payment_plan_period_count"] == 6
    assert cycle_section["plan_instalment_period_count"] == 6
    previous_section = section(report, "previous")
    assert previous_section["bank_transaction_amount_cents"] == 36000
    assert previous_section["bank_transaction_count"] == 2
    assert previous_section["credit_note_amount_cents"] == 4000
    assert previous_section["credit_note_count"] == 2
    assert previous_section["credit_note_count_delta"] == 4
    assert previous_section["dunning_notice_count"] == 0
    assert previous_section["dunning_notice_level"] == 0
    assert previous_section["journal_entry_count"] == 2
    assert previous_section["journal_entry_version"] == 3
    assert previous_section["payment_plan_count"] == 2
    assert previous_section["payment_plan_total_cents"] == 72000
    assert previous_section["period"] == "2026-05"
    assert previous_section["plan_instalment_count"] == 2
    assert previous_section["plan_instalment_sequence"] == 4
    gaps_section = section(report, "gaps")
    assert gaps_section["bank_fee_cents"] is None
    assert gaps_section["collection_cost_cents"] is None
    assert gaps_section["fx_gain_cents"] is None
    assert gaps_section["audit_fee_cents"] is None
    basis_section = section(report, "basis")
    # fmt: off
    assert sorted(basis_section) == [
        'bank_transaction', 'cohort', 'credit_note', 'dunning_notice', 'gaps',
        'journal_entry', 'payment_plan', 'plan_instalment', 'plan_instalment_agreement',
        'previous',
    ]
    # fmt: on
