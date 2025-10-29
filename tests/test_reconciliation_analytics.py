"""Reconciliation analytics: exact proof, matching, VAT, close figures."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses
from test_finance import seed_bank, seed_invoice, seed_payment, seed_vat_return
from test_finance_close import seed_item, seed_reconciliation

from creamline.domain_reconciliation_analytics import reconciliation_analytics_report

# code, account, period, statement, book, reconciled_on, end status
_RECS = (
    ("rec-p", "Operating", "2026-05", 110_000, 109_000, "2026-06-03", "completed"),
    ("rec-a", "Operating", "2026-06", 125_000, 120_000, "2026-07-04", "completed"),
    ("rec-b", "Savings", "2026-06", 80_000, 81_500, None, "draft"),
    ("rec-c", "Operating", "2026-06", 50_000, 50_000, "2026-07-01", "completed"),
    ("rec-d", "Petty", "2026-06", 1_000, 900, None, "void"),
)  # fmt: skip
# code, reconciliation, kind, amount, expected clear, end status
_ITEMS = (
    ("rec-p-deposit", "rec-p", "deposit_in_transit", 1_000, "2026-06-02", "cleared"),
    ("rec-a-deposit", "rec-a", "deposit_in_transit", 6_500, "2026-07-02", "recorded"),
    ("rec-a-cheque", "rec-a", "outstanding_cheque", -1_500, "2026-06-25", "cleared"),
    ("rec-b-fee", "rec-b", "bank_fee", -1_000, "2026-06-20", "recorded"),
    ("rec-b-interest", "rec-b", "interest", 200, None, "recorded"),
    ("rec-b-error", "rec-b", "error", -300, "2026-07-10", "recorded"),
)  # fmt: skip
# code, booked_on, amount, payment, end status
_LINES = (
    ("bt-p", "2026-05-20", 7_000, None, "unmatched"),
    ("bt-1", "2026-06-04", 4_000, "pay-1", "matched"),
    ("bt-2", "2026-06-11", 25_000, "pay-2", "matched"),
    ("bt-3", "2026-06-12", -3_500, None, "unmatched"),
    ("bt-4", "2026-06-25", 900, None, "unmatched"),
    ("bt-5", "2026-06-26", -1_200, None, "ignored"),
    ("bt-6", "2026-06-29", 4_000, None, "unmatched"),
)  # fmt: skip
# code, period, output, input, filed_on
_RETURNS = (
    ("vat-p", "2026-05", 90_000, 60_000, "2026-06-12"),
    ("vat-b", "2026-Q2", 10_000, 30_000, "2026-06-20"),
    ("vat-a", "2026-06", 120_000, 45_000, "2026-07-15"),
)  # fmt: skip


def seed_close(seeded: SeedStore) -> None:
    for code, account, period, statement, book, reconciled_on, _status in _RECS:
        seed_reconciliation(
            seeded, code, account_name=account, period=period,
            statement_balance_cents=statement, book_balance_cents=book,
            reconciled_on=reconciled_on,
        )  # fmt: skip
    for code, rec, kind, amount, expected, status in _ITEMS:
        seed_item(
            seeded, code, reconciliation=rec, kind=kind, amount_cents=amount,
            expected_clear_on=expected,
        )  # fmt: skip
        if status == "cleared":
            seeded.move("reconciling_item", code, "cleared")
    for code, _account, _period, _statement, _book, _on, status in _RECS:
        if status != "draft":
            seeded.move("bank_reconciliation", code, status)
    seed_invoice(seeded, amount_cents=100_000)
    seed_payment(seeded)
    seed_payment(seeded, "pay-2", paid_on="2026-06-10", amount_cents=25_000)
    for code, booked_on, amount, payment, status in _LINES:
        seed_bank(
            seeded, code, booked_on=booked_on, amount_cents=amount,
            description=f"{code} statement line", payment=payment,
        )  # fmt: skip
        if status != "unmatched":
            seeded.move("bank_transaction", code, status)
    for code, period, output, tax_input, filed_on in _RETURNS:
        seed_vat_return(
            seeded, code, period=period, output_tax_cents=output,
            input_tax_cents=tax_input, filed_on=filed_on,
        )  # fmt: skip
        seeded.move("vat_return", code, "filed")
    seeded.make(
        "period_close", "close-2026-05", period="2026-05",
        closed_on="2026-06-05", notes="May closed clean",
    )  # fmt: skip
    seeded.move("period_close", "close-2026-05", "closed")
    seeded.make("period_close", "close-2026-06", period="2026-06", notes="Savings rec still draft")


def test_reconciliation_proof_and_items(seeded: SeedStore) -> None:
    seed_close(seeded)
    rec = reconciliation_analytics_report(seeded, "2026-06")["bank_reconciliation"]
    assert isinstance(rec, dict)
    assert (rec["reconciliations"], rec["void"], rec["completion_share_bp"]) == (3, 1, 6667)
    assert rec["by_status"] == {"completed": 2, "draft": 1}
    assert rec["by_account"] == {"Operating": 2, "Savings": 1}
    assert (rec["explained_cents"], rec["unexplained_abs_cents"]) == (3_900, 400)
    assert rec["unexplained_entries"] == ["rec-b"]
    assert rec["statement_minus_book_cents"] == {
        "count": 3, "total": 3_500, "mean": 1_166, "median": 0, "min": -1_500, "max": 5_000,
    }  # fmt: skip
    assert rec["reconciled_lag_days"] == {
        "count": 2, "total": 5, "mean": 2, "median": 2, "min": 1, "max": 4,
    }  # fmt: skip
    assert rec["accounts_without_completed"] == ["Savings"]
    assert rec["items"] == {
        "entries": 5,
        "by_kind": {"bank_fee": 1, "deposit_in_transit": 1, "error": 1, "interest": 1,
                    "outstanding_cheque": 1},
        "by_status": {"cleared": 1, "recorded": 4},
        "signed_by_kind": {"bank_fee": -1_000, "deposit_in_transit": 6_500, "error": -300,
                           "interest": 200, "outstanding_cheque": -1_500},
        "gross_abs_cents": 9_500,
        "top_kind_by_abs": {"name": "deposit_in_transit", "cents": 6_500, "share_bp": 6842},
        "cleared_share_bp": 2000, "cleared_abs_share_bp": 1579,
        "stale_recorded": ["rec-b-fee"],
        "stale_days": {"count": 1, "total": 10, "mean": 10, "median": 10, "min": 10, "max": 10},
        "no_expected_date": ["rec-b-interest"],
    }  # fmt: skip
    assert rec["previous"] == {
        "period": "2026-05", "live": 1, "completed": 1, "explained_cents": 1_000,
        "live_delta": 2, "completed_delta": 1, "explained_delta_cents": 2_900,
    }  # fmt: skip


def test_bank_line_matching_and_ageing(seeded: SeedStore) -> None:
    seed_close(seeded)
    bank = reconciliation_analytics_report(seeded, "2026-06")["bank_lines"]
    assert bank == {
        "lines": 6,
        "by_status": {"ignored": 1, "matched": 2, "unmatched": 3},
        "inflow_cents": {"count": 4, "total": 33_900, "mean": 8_475, "median": 4_000,
                         "min": 900, "max": 25_000},
        "outflow_abs_cents": {"count": 2, "total": 4_700, "mean": 2_350, "median": 2_350,
                              "min": 1_200, "max": 3_500},
        "net_cents": 29_200,
        "matched_cents": 29_000,
        "match_share_bp": 4000,
        "matched_lag_days": {"count": 2, "total": 2, "mean": 1, "median": 1, "min": 1, "max": 1},
        "unmatched_cohort": {"lines": 3, "net_cents": 1_400},
        "unmatched_ageing_days": {"count": 4, "total": 65, "mean": 16, "median": 11,
                                  "min": 1, "max": 41},
        "unmatched_over_30_days": ["bt-p"],
        "oldest_unmatched": {"code": "bt-p", "days": 41},
        "duplicate_amounts": [{"amount_cents": 4_000, "codes": ["bt-1", "bt-6"]}],
    }  # fmt: skip


def test_vat_return_filed_and_close_lag(seeded: SeedStore) -> None:
    seed_close(seeded)
    report = reconciliation_analytics_report(seeded, "2026-06")
    vat = report["vat"]
    assert isinstance(vat, dict)
    assert vat["for_period"] == {
        "code": "vat-a", "status": "filed", "output_tax_cents": 120_000,
        "input_tax_cents": 45_000, "net_cents": 75_000, "position": "payable",
        "input_share_bp": 3750, "filed_on": "2026-07-15", "filed_lag_days": 15,
    }  # fmt: skip
    assert vat["filed_in_period"] == {
        "returns": 2, "codes": ["vat-p", "vat-b"], "net_cents": 10_000,
    }  # fmt: skip
    assert vat["previous_for_period"] == {
        "period": "2026-05", "code": "vat-p", "net_cents": 30_000, "input_share_bp": 6667,
        "net_delta_cents": 45_000, "net_delta_bp": 15_000, "input_share_delta_bp": -2917,
    }  # fmt: skip
    assert report["period_close"] == {
        "status": "open", "closed_on": None, "lag_days": None, "notes_recorded": True,
        "previous": {"period": "2026-05", "status": "closed",
                     "closed_on": "2026-06-05", "lag_days": 5},
        "lag_delta_days": None,
    }  # fmt: skip
    assert report["gaps"] == {
        "item_cleared_lag_days": None, "vat_taxable_base_cents": None,
        "close_reopen_count": None, "reconciliation_reviewer": None,
    }  # fmt: skip


def test_closed_period_lag_and_empty_period(seeded: SeedStore) -> None:
    seed_reconciliation(
        seeded, "rec-x", statement_balance_cents=50_000, book_balance_cents=50_000,
        reconciled_on="2026-07-02",
    )  # fmt: skip
    seeded.move("bank_reconciliation", "rec-x", "completed")
    seeded.make(
        "period_close", "close-2026-06", period="2026-06",
        closed_on="2026-07-06", notes="closed after bank rec",
    )  # fmt: skip
    seeded.move("period_close", "close-2026-06", "closed")
    close = reconciliation_analytics_report(seeded, "2026-06")["period_close"]
    assert isinstance(close, dict)
    assert (close["status"], close["lag_days"], close["lag_delta_days"]) == ("closed", 6, None)
    empty = reconciliation_analytics_report(seeded, "2026-08")
    rec, bank, vat = empty["bank_reconciliation"], empty["bank_lines"], empty["vat"]
    assert isinstance(rec, dict) and isinstance(bank, dict) and isinstance(vat, dict)
    assert (rec["reconciliations"], rec["completion_share_bp"]) == (0, None)
    items = rec["items"]
    assert isinstance(items, dict)
    assert (items["entries"], items["top_kind_by_abs"], items["cleared_share_bp"]) == (
        0,
        None,
        None,
    )
    assert (bank["lines"], bank["match_share_bp"], bank["oldest_unmatched"]) == (0, None, None)
    assert bank["duplicate_amounts"] == []
    assert vat["for_period"] is None
    previous = vat["previous_for_period"]
    assert isinstance(previous, dict)
    assert (previous["code"], previous["net_delta_cents"]) == (None, None)
    assert empty["period_close"] == {
        "status": "not_started", "closed_on": None, "lag_days": None, "notes_recorded": False,
        "previous": {"period": "2026-07", "status": "not_started",
                     "closed_on": None, "lag_days": None},
        "lag_delta_days": None,
    }  # fmt: skip
    with refuses("invalid_period"):
        reconciliation_analytics_report(seeded, "2026-13")


def test_reconciliation_analytics_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("finance").json("reconciliation-analytics", "2026-06")
    assert result["period"] == "2026-06"
    assert result["bank_reconciliation"]["reconciliations"] == 0
