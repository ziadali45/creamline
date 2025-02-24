"""Finance close: balanced journals, reconciliation proof, period blockers."""

from __future__ import annotations

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses, seeder

from creamline.domain_finance_close import close_checklist, journal_register, trial_balance

seed_entry = seeder(
    "journal_entry",
    {"posted_on": "2026-06-15", "memo": "June depreciation", "source": "depreciation"},
    code="je-1",
)
seed_line = seeder("journal_line", {"entry": "je-1", "account": "cash"})
seed_item = seeder("reconciling_item", {"reconciliation": "rec-1"})
seed_reconciliation = seeder(
    "bank_reconciliation",
    {
        "account_name": "Operating",
        "period": "2026-06",
        "statement_balance_cents": 125_000,
        "book_balance_cents": 120_000,
    },
    code="rec-1",
)


def seed_balanced_journal(seeded: SeedStore, code: str = "je-1", amount: int = 40_000) -> None:
    seed_entry(seeded, code)
    seed_line(seeded, f"{code}-dr", entry=code, account="depreciation_expense", debit_cents=amount)
    seed_line(
        seeded,
        f"{code}-cr",
        entry=code,
        account="accumulated_depreciation",
        credit_cents=amount,
    )


def test_journal_line_sides_and_draft_only(seeded: SeedStore) -> None:
    seed_entry(seeded)
    with refuses("journal_line_sides"):
        seed_line(seeded, "both", debit_cents=100, credit_cents=100)
    with refuses("journal_line_sides"):
        seed_line(seeded, "neither")
    seed_line(seeded, "je-1-dr", account="rent_expense", debit_cents=9_500)
    seed_line(seeded, "je-1-cr", credit_cents=9_500)
    with refuses("segregation_of_duties"):
        seeded.move("journal_entry", "je-1", "approved", actor=MAKER)
    seeded.move("journal_entry", "je-1", "approved", actor=ADMIN)
    with refuses("journal_not_draft"):
        seed_line(seeded, "late", credit_cents=1)
    assert seeded.move("journal_entry", "je-1", "posted", actor=ADMIN)["status"] == "posted"


def test_unbalanced_journal_cannot_post(seeded: SeedStore) -> None:
    seed_entry(seeded, "je-short")
    seed_line(seeded, "short-dr", entry="je-short", account="wages_expense", debit_cents=12_000)
    seed_line(seeded, "short-cr", entry="je-short", account="wages_payable", credit_cents=11_999)
    seeded.move("journal_entry", "je-short", "approved", actor=ADMIN)
    with refuses("journal_unbalanced"):
        seeded.move("journal_entry", "je-short", "posted", actor=ADMIN)
    seed_entry(seeded, "je-lonely", memo="one-sided memo")
    seed_line(seeded, "lonely-dr", entry="je-lonely", debit_cents=500)
    seeded.move("journal_entry", "je-lonely", "approved", actor=ADMIN)
    with refuses("journal_too_few_lines"):
        seeded.move("journal_entry", "je-lonely", "posted", actor=ADMIN)
    register = journal_register(seeded, "2026-06")
    assert register["by_status"] == {"approved": 2}
    assert register["unbalanced_drafts"] == []


def test_trial_balance_from_posted_only(seeded: SeedStore) -> None:
    seed_balanced_journal(seeded, "je-1", 40_000)
    seed_balanced_journal(seeded, "je-2", 15_250)
    seed_entry(seeded, "je-draft", posted_on="2026-06-20", memo="not yet approved")
    seed_line(seeded, "draft-dr", entry="je-draft", debit_cents=777_000)
    for code in ("je-1", "je-2"):
        seeded.move("journal_entry", code, "approved", actor=ADMIN)
        seeded.move("journal_entry", code, "posted", actor=ADMIN)
    balance = trial_balance(seeded, "2026-06")
    assert balance["posted_entries"] == 2
    assert balance["total_debit_cents"] == 55_250
    assert balance["total_credit_cents"] == 55_250
    assert balance["balanced"] is True
    accounts = {row["account"]: row for row in balance["accounts"]}  # type: ignore[union-attr]
    assert accounts["depreciation_expense"]["net_cents"] == 55_250
    assert accounts["accumulated_depreciation"]["net_cents"] == -55_250
    assert "cash" not in accounts
    assert trial_balance(seeded, "2026-07")["posted_entries"] == 0


def test_reconciliation_must_explain_difference(seeded: SeedStore) -> None:
    seed_reconciliation(seeded)  # statement 125000, book 120000
    with refuses("reconciliation_unexplained"):
        seeded.move("bank_reconciliation", "rec-1", "completed")
    with refuses("reconciling_item_zero"):
        seed_item(seeded, "zero", kind="bank_fee", amount_cents=0)
    seed_item(
        seeded,
        "deposit",
        kind="deposit_in_transit",
        amount_cents=6_500,
        expected_clear_on="2026-07-02",
    )
    seed_item(
        seeded,
        "cheque",
        kind="outstanding_cheque",
        amount_cents=-1_500,
    )
    completed = seeded.move("bank_reconciliation", "rec-1", "completed")
    assert completed["reconciled_on"] is not None
    with refuses("reconciliation_not_draft"):
        seed_item(
            seeded,
            "late-item",
            kind="interest",
            amount_cents=25,
        )


def test_period_close_blockers_then_close_and_reopen(seeded: SeedStore) -> None:
    seed_entry(seeded, "je-open", memo="still drafting")
    seed_reconciliation(seeded)
    seeded.make("period_close", "close-2026-06", period="2026-06")
    checklist = close_checklist(seeded, "2026-06")
    assert checklist["ready_to_close"] is False
    assert checklist["draft_journals"] == ["je-open"]
    assert checklist["draft_reconciliations"] == ["rec-1"]
    assert checklist["blocker_count"] == 2
    with refuses("period_close_blocked"):
        seeded.move("period_close", "close-2026-06", "closed")
    seeded.move("journal_entry", "je-open", "void")
    seed_item(
        seeded,
        "explain",
        kind="deposit_in_transit",
        amount_cents=5_000,
    )
    seeded.move("bank_reconciliation", "rec-1", "completed")
    assert close_checklist(seeded, "2026-06")["ready_to_close"] is True
    closed = seeded.move("period_close", "close-2026-06", "closed")
    assert closed["closed_on"] is not None
    reopened = seeded.move("period_close", "close-2026-06", "open")
    assert reopened["closed_on"] is None
    with refuses("invalid_period"):
        seeded.make("period_close", "close-bad", period="2026-13")


def test_finance_close_cli(cli_admin: Cli) -> None:
    finance = cli_admin.group("finance")
    finance.ok(
        "journal-entry",
        "add",
        "--code",
        "je-cli",
        "--posted-on",
        "2026-06-10",
        "--memo",
        "CLI accrual",
        "--source",
        "accrual",
        actor=MAKER,
    )
    finance.ok(
        "journal-line",
        "add",
        "--code",
        "je-cli-dr",
        "--entry",
        "je-cli",
        "--account",
        "utilities_expense",
        "--debit-cents",
        "8200",
    )
    finance.ok(
        "journal-line",
        "add",
        "--code",
        "je-cli-cr",
        "--entry",
        "je-cli",
        "--account",
        "accrued_liabilities",
        "--credit-cents",
        "8200",
    )
    finance.ok("journal-entry", "transition", "je-cli", "approved")
    finance.ok("journal-entry", "transition", "je-cli", "posted")
    balance = finance.json("trial-balance", "2026-06")
    assert balance["balanced"] is True and balance["total_debit_cents"] == 8200
    checklist = finance.json("close-checklist", "2026-06")
    assert checklist["ready_to_close"] is True
    assert finance.json("journal-register", "2026-06")["by_status"] == {"posted": 1}


def test_period_reports_query_lines_once_not_per_entry(seeded: SeedStore) -> None:
    for index, amount in enumerate((10_000, 20_000, 30_000), start=1):
        code = f"je-{index}"
        seed_balanced_journal(seeded, code, amount)
        seeded.move("journal_entry", code, "approved", actor=ADMIN)
        seeded.move("journal_entry", code, "posted", actor=ADMIN)
    statements: list[str] = []
    seeded.conn.set_trace_callback(statements.append)
    try:
        balance = trial_balance(seeded, "2026-06")
        register = journal_register(seeded, "2026-06")
    finally:
        seeded.conn.set_trace_callback(None)
    line_queries = [sql for sql in statements if 'SELECT * FROM "journal_lines"' in sql]
    # One batched line read per report (plus its exhaustive-or-refuse
    # COUNT), however many entries the period holds: no N+1.
    assert len(line_queries) == 2
    assert balance["total_debit_cents"] == 60_000
    assert balance["total_credit_cents"] == 60_000
    assert register["by_status"] == {"posted": 3}
    assert all(row["balanced"] for row in register["entries"])  # type: ignore[union-attr]
