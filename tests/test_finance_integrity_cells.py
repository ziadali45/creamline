"""Finance integrity cells, empty period, and CLI."""

from __future__ import annotations

from conftest import Cli, SeedStore, section
from test_finance_integrity import _finance_scenario

from creamline.domain_finance_integrity import finance_integrity_report


def test_finance_integrity_cells(seeded: SeedStore) -> None:
    _finance_scenario(seeded)
    report = finance_integrity_report(seeded, "2026-06")
    credit_note_cells = section(report, "credit_note")["by_reason"]
    assert isinstance(credit_note_cells, dict)
    # fmt: off
    assert credit_note_cells["damaged"] == {
        'cnote_amount_cents_mean': 3000, 'cnote_amount_cents_total': 3000,
        'cnote_by_status': {'void': 1}, 'cnote_codes': ['credit-note-5'],
        'cnote_count': 1, 'cnote_live': 0, 'cnote_own_count': 1, 'cnote_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert credit_note_cells["other"] == {
        'cnote_amount_cents_mean': 2000, 'cnote_amount_cents_total': 2000,
        'cnote_by_status': {'issued': 1}, 'cnote_codes': ['credit-note-4'],
        'cnote_count': 1, 'cnote_live': 1, 'cnote_own_count': 1, 'cnote_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "credit_note")["cnote_status_matrix"] == {
        'damaged|void': 1, 'other|issued': 1, 'pricing|draft': 1, 'quality|issued': 1,
        'quality|void': 1, 'short_delivery|void': 1,
    }
    # fmt: on
    payment_plan_cells = section(report, "payment_plan")["by_invoice"]
    assert isinstance(payment_plan_cells, dict)
    # fmt: off
    assert payment_plan_cells["invoice-0"] == {
        'pplan_by_status': {'active': 1}, 'pplan_codes': ['payment-plan-3'],
        'pplan_count': 1, 'pplan_instalments_total': 3, 'pplan_live': 1,
        'pplan_share_bp': 1667, 'pplan_total_cents_mean': 30000,
        'pplan_total_cents_total': 30000,
    }
    # fmt: on
    # fmt: off
    assert payment_plan_cells["invoice-1"] == {
        'pplan_by_status': {'defaulted': 3}, 'pplan_codes': ['payment-plan-1',
        'payment-plan-4', 'payment-plan-7'], 'pplan_count': 3,
        'pplan_instalments_total': 9, 'pplan_live': 0, 'pplan_share_bp': 5000,
        'pplan_total_cents_mean': 36000, 'pplan_total_cents_total': 108000,
    }
    # fmt: on
    # fmt: off
    assert section(report, "payment_plan")["pplan_status_matrix"] == {
        'invoice-0|active': 1, 'invoice-1|defaulted': 3, 'invoice-2|cancelled': 2,
    }
    # fmt: on
    plan_instalment_cells = section(report, "plan_instalment")["by_plan"]
    assert isinstance(plan_instalment_cells, dict)
    # fmt: off
    assert plan_instalment_cells["payment-plan-1"] == {
        'pinstalment_amount_cents_total': 12000, 'pinstalment_by_status': {'missed': 1},
        'pinstalment_codes': ['plan-instalment-1'], 'pinstalment_count': 1,
        'pinstalment_live': 1, 'pinstalment_sequence_mean': 2,
        'pinstalment_sequence_total': 2, 'pinstalment_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert plan_instalment_cells["payment-plan-2"] == {
        'pinstalment_amount_cents_total': 14000, 'pinstalment_by_status': {'waived': 1},
        'pinstalment_codes': ['plan-instalment-2'], 'pinstalment_count': 1,
        'pinstalment_live': 0, 'pinstalment_sequence_mean': 3,
        'pinstalment_sequence_total': 3, 'pinstalment_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "plan_instalment")["pinstalment_status_matrix"] == {
        'payment-plan-1|missed': 1, 'payment-plan-2|waived': 1, 'payment-plan-3|due': 1,
        'payment-plan-4|missed': 1, 'payment-plan-5|waived': 1,
        'payment-plan-7|missed': 1,
    }
    # fmt: on
    journal_entry_cells = section(report, "journal_entry")["by_source"]
    assert isinstance(journal_entry_cells, dict)
    # fmt: off
    assert journal_entry_cells["accrual"] == {
        'jentry_by_status': {'void': 1}, 'jentry_codes': ['journal-entry-1'],
        'jentry_count': 1, 'jentry_live': 0, 'jentry_own_count': 1,
        'jentry_share_bp': 1667, 'jentry_version_mean': 2, 'jentry_version_total': 2,
    }
    # fmt: on
    # fmt: off
    assert journal_entry_cells["correction"] == {
        'jentry_by_status': {'draft': 1}, 'jentry_codes': ['journal-entry-3'],
        'jentry_count': 1, 'jentry_live': 1, 'jentry_own_count': 1,
        'jentry_share_bp': 1667, 'jentry_version_mean': 1, 'jentry_version_total': 1,
    }
    # fmt: on
    # fmt: off
    assert section(report, "journal_entry")["jentry_status_matrix"] == {
        'accrual|void': 1, 'correction|draft': 1, 'depreciation|approved': 1,
        'depreciation|void': 1, 'manual|void': 1, 'opening|approved': 1,
    }
    # fmt: on
    dunning_notice_cells = section(report, "dunning_notice")["by_channel"]
    assert isinstance(dunning_notice_cells, dict)
    # fmt: off
    assert dunning_notice_cells["email"] == {
        'dnotice_by_status': {'sent': 3}, 'dnotice_codes': ['dunning-notice-0',
        'dunning-notice-3', 'dunning-notice-6'], 'dnotice_count': 3,
        'dnotice_fee_cents_total': 1500, 'dnotice_level_mean': 2,
        'dnotice_level_total': 6, 'dnotice_live': 3, 'dnotice_share_bp': 3333,
    }
    # fmt: on
    # fmt: off
    assert dunning_notice_cells["phone"] == {
        'dnotice_by_status': {'acknowledged': 2, 'void': 1},
        'dnotice_codes': ['dunning-notice-2', 'dunning-notice-5', 'dunning-notice-8'],
        'dnotice_count': 3, 'dnotice_fee_cents_total': 1500, 'dnotice_level_mean': 2,
        'dnotice_level_total': 6, 'dnotice_live': 2, 'dnotice_share_bp': 3333,
    }
    # fmt: on
    # fmt: off
    assert section(report, "dunning_notice")["dnotice_status_matrix"] == {
        'email|sent': 3, 'phone|acknowledged': 2, 'phone|void': 1,
        'post|acknowledged': 1, 'post|void': 2,
    }
    # fmt: on
    bank_transaction_cells = section(report, "bank_transaction")["by_description"]
    assert isinstance(bank_transaction_cells, dict)
    # fmt: off
    assert bank_transaction_cells["description 1"] == {
        'btransaction_amount_cents_mean': 18000,
        'btransaction_amount_cents_total': 18000,
        'btransaction_by_status': {'unmatched': 1},
        'btransaction_codes': ['bank-transaction-1'], 'btransaction_count': 1,
        'btransaction_live': 1, 'btransaction_own_count': 1,
        'btransaction_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert bank_transaction_cells["description 2"] == {
        'btransaction_amount_cents_mean': 21000,
        'btransaction_amount_cents_total': 21000,
        'btransaction_by_status': {'unmatched': 1},
        'btransaction_codes': ['bank-transaction-2'], 'btransaction_count': 1,
        'btransaction_live': 1, 'btransaction_own_count': 1,
        'btransaction_share_bp': 1667,
    }
    # fmt: on
    # fmt: off
    assert section(report, "bank_transaction")["btransaction_status_matrix"] == {
        'description 1|unmatched': 1, 'description 2|unmatched': 1,
        'description 3|unmatched': 1, 'description 4|unmatched': 1,
        'description 5|unmatched': 1, 'description 7|unmatched': 1,
    }
    # fmt: on


def test_finance_integrity_empty(seeded: SeedStore) -> None:
    report = finance_integrity_report(seeded, "2027-01")
    assert section(report, "credit_note")["cnote_period_count"] == 0
    assert section(report, "credit_note")["cnote_live_bp"] is None
    assert section(report, "payment_plan")["pplan_period_count"] == 0
    assert section(report, "payment_plan")["pplan_live_bp"] is None
    assert section(report, "plan_instalment")["pinstalment_period_count"] == 0
    assert section(report, "plan_instalment")["pinstalment_live_bp"] is None
    assert section(report, "journal_entry")["jentry_period_count"] == 0
    assert section(report, "journal_entry")["jentry_live_bp"] is None
    assert section(report, "dunning_notice")["dnotice_period_count"] == 0
    assert section(report, "dunning_notice")["dnotice_live_bp"] is None
    assert section(report, "bank_transaction")["btransaction_period_count"] == 0
    assert section(report, "bank_transaction")["btransaction_live_bp"] is None
    assert section(report, "gaps")["bank_fee_cents"] is None
    assert section(report, "gaps")["collection_cost_cents"] is None
    assert section(report, "gaps")["fx_gain_cents"] is None
    assert section(report, "gaps")["audit_fee_cents"] is None


def test_finance_integrity_cli(cli_admin: Cli) -> None:
    group = cli_admin.group("finance")
    report = group.json("finance-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["gaps"]["bank_fee_cents"] is None
    text = group.ok("finance-integrity", "2026-06").out
    assert "bank_fee_cents" in text
