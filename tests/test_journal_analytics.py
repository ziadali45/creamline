"""Journal analytics: exact cohort, concentration, backlog figures."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore, refuses
from test_finance_close import seed_entry, seed_line

from creamline.domain_journal_analytics import journal_analytics_report

# code, posted_on, source, end status, lines (account, debit, credit)
_ENTRIES = (
    ("je-p1", "2026-05-10", "manual", "posted",
     (("rent_expense", 28_000, 0), ("cash", 0, 28_000))),
    ("je-p2", "2026-05-11", "accrual", "posted",
     (("wages_expense", 45_000, 0), ("wages_payable", 0, 45_000))),
    ("je-a", "2026-06-03", "manual", "posted",
     (("rent_expense", 30_000, 0), ("utilities_expense", 10_000, 0), ("cash", 0, 40_000))),
    ("je-b", "2026-06-03", "accrual", "posted",
     (("wages_expense", 50_000, 0), ("wages_payable", 0, 50_000))),
    ("je-c", "2026-06-17", "correction", "posted",
     (("cash", 5_000, 0), ("rent_expense", 0, 5_000))),
    ("je-d", "2026-06-28", "depreciation", "posted",
     (("depreciation_expense", 12_000, 0), ("accumulated_depreciation", 0, 12_000))),
    ("je-e", "2026-06-20", "manual", "draft",
     (("supplies_expense", 7_000, 0), ("cash", 0, 6_000))),
    ("je-f", "2026-06-21", "accrual", "approved",
     (("utilities_expense", 8_000, 0), ("accrued_liabilities", 0, 8_000))),
    ("je-g", "2026-06-22", "manual", "void",
     (("misc_expense", 2_000, 0), ("cash", 0, 2_000))),
    ("je-h", "2026-06-29", "manual", "draft", (("suspense", 1_500, 0),)),
)  # fmt: skip


def seed_journal(seeded: SeedStore) -> None:
    for code, posted_on, source, status, lines in _ENTRIES:
        seed_entry(seeded, code, posted_on=posted_on, source=source, memo=f"{code} memo")
        for index, (account, debit, credit) in enumerate(lines, start=1):
            seed_line(
                seeded, f"{code}-{index}", entry=code, account=account,
                debit_cents=debit, credit_cents=credit,
            )  # fmt: skip
        if status in ("approved", "posted"):
            seeded.move("journal_entry", code, "approved", actor=ADMIN)
        if status == "posted":
            seeded.move("journal_entry", code, "posted", actor=ADMIN)
        if status == "void":
            seeded.move("journal_entry", code, "void")


def test_cohort_and_posted_concentration(seeded: SeedStore) -> None:
    seed_journal(seeded)
    report = journal_analytics_report(seeded, "2026-06")
    assert report["cohort"] == {
        "entries": 8,
        "by_status": {"approved": 1, "draft": 2, "posted": 4, "void": 1},
        "by_source": {"accrual": 2, "correction": 1, "depreciation": 1, "manual": 4},
        "posted_share_bp": 5000,
        "void_share_bp": 1250,
    }
    posted = report["posted"]
    assert isinstance(posted, dict)
    assert posted["entries"] == 4
    assert posted["value_cents"] == {
        "count": 4, "total": 107_000, "mean": 26_750, "median": 26_000,
        "min": 5_000, "max": 50_000,
    }  # fmt: skip
    assert posted["lines_per_entry"] == {
        "count": 4, "total": 9, "mean": 2, "median": 2, "min": 2, "max": 3,
    }  # fmt: skip
    assert posted["by_source"] == {
        "accrual": 1, "correction": 1, "depreciation": 1, "manual": 1,
    }  # fmt: skip
    assert posted["manual_or_correction"] == {
        "entries": 2, "entry_share_bp": 5000, "value_cents": 45_000, "value_share_bp": 4206,
    }  # fmt: skip
    assert posted["top_entry"] == {"name": "je-b", "cents": 50_000, "share_bp": 4673}
    assert posted["top_two_share_bp"] == 8411
    assert posted["posting_days"] == {
        "active_days": 3, "busiest_day": "2026-06-03", "busiest_entries": 2,
        "weekend_entries": ["je-d"],
    }  # fmt: skip


def test_account_concentration_and_direction(seeded: SeedStore) -> None:
    seed_journal(seeded)
    accounts = journal_analytics_report(seeded, "2026-06")["accounts"]
    assert accounts == {
        "distinct": 7,
        "debit_cents": 107_000,
        "credit_cents": 107_000,
        "balanced": True,
        "top_debit": {"name": "wages_expense", "cents": 50_000, "share_bp": 4673},
        "top_credit": {"name": "wages_payable", "cents": 50_000, "share_bp": 4673},
        "debit_only": 3,
        "credit_only": 2,
        "both_sides": 2,
        "net_debit": 4,
        "net_credit": 3,
        "net_zero": 0,
        "repeat_accounts": ["cash", "rent_expense"],
        "max_entries_per_account": 2,
        "same_account_both_sides_entries": [],
    }


def test_backlog_and_previous_period(seeded: SeedStore) -> None:
    seed_journal(seeded)
    report = journal_analytics_report(seeded, "2026-06")
    assert report["backlog"] == {
        "entries": 3,
        "by_status": {"approved": 1, "draft": 2},
        "debit_cents": 16_500,
        "balanced_entries": ["je-f"],
        "balanced_value_cents": 8_000,
        "unbalanced_gap_cents": {
            "count": 2,
            "total": 2_500,
            "mean": 1_250,
            "median": 1_250,
            "min": 1_000,
            "max": 1_500,
        },
        "too_few_lines": ["je-h"],
        "days_to_period_end": {
            "count": 3,
            "total": 20,
            "mean": 6,
            "median": 9,
            "min": 1,
            "max": 10,
        },
        "over_7_days": ["je-e", "je-f"],
    }
    assert report["previous"] == {
        "period": "2026-05",
        "posted_entries": 2,
        "posted_value_cents": 73_000,
        "manual_or_correction_value_share_bp": 3836,
        "posted_entries_delta": 2,
        "posted_value_delta_cents": 34_000,
        "posted_value_delta_bp": 4657,
        "manual_or_correction_share_delta_bp": 370,
    }
    assert report["gaps"] == {
        "approval_lag_days": None, "approver_concentration": None, "account_type_mix": None,
    }  # fmt: skip


def test_empty_period_states_none_not_zero(seeded: SeedStore) -> None:
    report = journal_analytics_report(seeded, "2026-06")
    assert report["cohort"] == {
        "entries": 0, "by_status": {}, "by_source": {},
        "posted_share_bp": None, "void_share_bp": None,
    }  # fmt: skip
    posted = report["posted"]
    assert isinstance(posted, dict)
    assert posted["top_entry"] is None and posted["top_two_share_bp"] is None
    assert posted["posting_days"] == {
        "active_days": 0, "busiest_day": None, "busiest_entries": 0, "weekend_entries": [],
    }  # fmt: skip
    accounts = report["accounts"]
    assert isinstance(accounts, dict)
    assert accounts["distinct"] == 0 and accounts["top_debit"] is None
    assert accounts["balanced"] is True
    previous = report["previous"]
    assert isinstance(previous, dict)
    assert previous["posted_value_delta_bp"] is None
    assert previous["manual_or_correction_share_delta_bp"] is None
    with refuses("invalid_period"):
        journal_analytics_report(seeded, "2026-13")


def test_journal_analytics_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("finance").json("journal-analytics", "2026-06")
    assert result["period"] == "2026-06"
    assert result["cohort"]["entries"] == 0
