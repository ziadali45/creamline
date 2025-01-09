"""Month-end close: balanced journals, reconciled bank, closed periods.

A journal posts only when its lines balance to the cent. A bank
reconciliation completes only when book balance plus explained items
equals the statement. A period closes only when no draft journal or
draft reconciliation for that period is still open, so the close
checklist is the same computation the transition enforces.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import period_bounds


def _entry_lines(store: Store, entry_code: str) -> list[Record]:
    return store.all_records("journal_line", filters={"entry": entry_code, "status": "recorded"})


def _lines_by_entry(store: Store, entry_codes: list[str]) -> dict[str, list[Record]]:
    """Recorded lines for many entries in one store read, grouped.

    Reports over a period must not query per journal entry: one
    exhaustive scan of recorded lines, grouped in memory, keeps
    the query count flat however many entries the period holds.
    """
    wanted = set(entry_codes)
    grouped: dict[str, list[Record]] = {code: [] for code in entry_codes}
    for line in store.all_records("journal_line", filters={"status": "recorded"}):
        if str(line["entry"]) in wanted:
            grouped[str(line["entry"])].append(line)
    return grouped


def _line_totals(lines: list[Record]) -> tuple[int, int]:
    debits = sum(int(line["debit_cents"] or 0) for line in lines)
    credits = sum(int(line["credit_cents"] or 0) for line in lines)
    return debits, credits


def _period_entries(store: Store, period: str, status: str | None = None) -> list[Record]:
    start, end = period_bounds(period)
    filters: dict[str, Value] | None = {"status": status} if status else None
    return [
        entry
        for entry in store.all_records("journal_entry", filters=filters)
        if start.isoformat() <= str(entry["posted_on"]) <= end.isoformat()
    ]


def _line_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    debit, credit = int(values.get("debit_cents") or 0), int(values.get("credit_cents") or 0)
    if (debit > 0) == (credit > 0):
        raise ValidationError(
            "journal_line_sides",
            f"exactly one side must be positive, got debit {debit} credit {credit}",
        )
    entry = store.get("journal_entry", str(values.get("entry")))
    require_status(
        entry, "draft", "journal_not_draft", "lines change only while the entry is a draft"
    )


def _entry_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "posted":
        return
    lines = _entry_lines(store, str(record["code"]))
    debits, credits = _line_totals(lines)
    if len(lines) < 2:
        raise conflict(
            "journal_too_few_lines",
            f"journal {record['code']!r} has {len(lines)} lines; posting needs at least two",
        )
    if debits != credits:
        raise conflict(
            "journal_unbalanced",
            f"journal {record['code']!r} debits {debits} do not equal credits {credits}",
        )


def _reconciliation_items(store: Store, code: str) -> list[Record]:
    return [
        item
        for item in store.all_records("reconciling_item", filters={"reconciliation": code})
        if item["status"] in ("recorded", "cleared")
    ]


def _item_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    if int(values.get("amount_cents") or 0) == 0:
        raise ValidationError("reconciling_item_zero", "an explained difference cannot be zero")
    parent = store.get("bank_reconciliation", str(values.get("reconciliation")))
    require_status(
        parent,
        "draft",
        "reconciliation_not_draft",
        "items change only while the reconciliation is a draft",
    )


def _reconciliation_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "completed":
        return
    explained = sum(
        int(item["amount_cents"] or 0) for item in _reconciliation_items(store, str(record["code"]))
    )
    book = int(record["book_balance_cents"] or 0)
    statement = int(record["statement_balance_cents"] or 0)
    if book + explained != statement:
        raise conflict(
            "reconciliation_unexplained",
            f"book {book} plus items {explained} does not reach statement {statement}; "
            f"{statement - book - explained} cents unexplained",
        )


def _reconciliation_after(store: Store, record: Record, actor: str) -> None:
    if record["status"] == "completed" and not record.get("reconciled_on"):
        store.adjust(
            "bank_reconciliation",
            str(record["code"]),
            {"reconciled_on": date.today().isoformat()},
            actor,
            "reconciliation_completed",
            str(record["period"]),
        )


def _close_blockers(store: Store, period: str) -> dict[str, list[str]]:
    draft_journals = [str(e["code"]) for e in _period_entries(store, period, "draft")]
    approved_unposted = [str(e["code"]) for e in _period_entries(store, period, "approved")]
    draft_reconciliations = [
        str(row["code"])
        for row in store.all_records("bank_reconciliation", filters={"status": "draft"})
        if str(row["period"]) == period
    ]
    return {
        "draft_journals": draft_journals,
        "approved_unposted_journals": approved_unposted,
        "draft_reconciliations": draft_reconciliations,
    }


def _close_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))


def _close_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "closed":
        return
    blockers = _close_blockers(store, str(record["period"]))
    open_items = {name: codes for name, codes in blockers.items() if codes}
    if open_items:
        detail = "; ".join(f"{name}: {', '.join(codes)}" for name, codes in open_items.items())
        raise conflict(
            "period_close_blocked", f"period {record['period']} cannot close yet ({detail})"
        )


def _close_after(store: Store, record: Record, actor: str) -> None:
    if record["status"] == "closed" and not record.get("closed_on"):
        store.adjust(
            "period_close",
            str(record["code"]),
            {"closed_on": date.today().isoformat()},
            actor,
            "period_closed",
            str(record["period"]),
        )
    if record["status"] == "open" and record.get("closed_on"):
        store.adjust(
            "period_close",
            str(record["code"]),
            {"closed_on": None},
            actor,
            "period_reopened",
            str(record["period"]),
        )


register("journal_line", validate=_line_validate)
register("journal_entry", before_transition=_entry_transition)
register("reconciling_item", validate=_item_validate)
register(
    "bank_reconciliation",
    before_transition=_reconciliation_transition,
    after_transition=_reconciliation_after,
)
register(
    "period_close",
    validate=_close_validate,
    before_transition=_close_transition,
    after_transition=_close_after,
)


def trial_balance(store: Store, period: str) -> dict[str, object]:
    """Debit and credit totals per account from posted journals."""
    posted = _period_entries(store, period, "posted")
    lines_by_entry = _lines_by_entry(store, [str(entry["code"]) for entry in posted])
    accounts: dict[str, dict[str, int]] = {}
    for entry in posted:
        for line in lines_by_entry[str(entry["code"])]:
            bucket = accounts.setdefault(
                str(line["account"]), {"debit_cents": 0, "credit_cents": 0}
            )
            bucket["debit_cents"] += int(line["debit_cents"] or 0)
            bucket["credit_cents"] += int(line["credit_cents"] or 0)
    rows = [
        {
            "account": account,
            **totals,
            "net_cents": totals["debit_cents"] - totals["credit_cents"],
        }
        for account, totals in sorted(accounts.items())
    ]
    total_debit = sum(totals["debit_cents"] for totals in accounts.values())
    total_credit = sum(totals["credit_cents"] for totals in accounts.values())
    return {
        "period": period,
        "posted_entries": len(posted),
        "accounts": rows,
        "total_debit_cents": total_debit,
        "total_credit_cents": total_credit,
        "balanced": total_debit == total_credit,
    }


def close_checklist(store: Store, period: str) -> dict[str, object]:
    """Everything still blocking a period close, plus close state."""
    blockers = _close_blockers(store, period)
    close = next(
        (row for row in store.all_records("period_close") if str(row["period"]) == period),
        None,
    )
    reconciliations = [
        row
        for row in store.all_records("bank_reconciliation")
        if str(row["period"]) == period and row["status"] != "void"
    ]
    return {
        "period": period,
        **blockers,
        "blocker_count": sum(len(codes) for codes in blockers.values()),
        "ready_to_close": not any(blockers.values()),
        "close_status": str(close["status"]) if close else "not_started",
        "closed_on": close["closed_on"] if close else None,
        "reconciliations": [
            pick(row, "code", "account_name", "status", "statement_balance_cents")
            for row in reconciliations
        ],
        "unmatched_bank_lines": len(
            store.all_records("bank_transaction", filters={"status": "unmatched"})
        ),
    }


def journal_register(store: Store, period: str) -> dict[str, object]:
    """Journals in a period by status, with balance state per entry."""
    entries = _period_entries(store, period)
    lines_by_entry = _lines_by_entry(store, [str(entry["code"]) for entry in entries])
    rows: list[dict[str, object]] = []
    for entry in entries:
        lines = lines_by_entry[str(entry["code"])]
        debits, credits = _line_totals(lines)
        rows.append(
            {
                **pick(entry, "code", "posted_on", "memo", "source", "status"),
                "lines": len(lines),
                "debit_cents": debits,
                "credit_cents": credits,
                "balanced": debits == credits and len(lines) >= 2,
            }
        )
    by_status: dict[str, int] = {}
    for entry in entries:
        by_status[str(entry["status"])] = by_status.get(str(entry["status"]), 0) + 1
    return {
        "period": period,
        "entries": rows,
        "by_status": by_status,
        "unbalanced_drafts": [
            row["code"] for row in rows if row["status"] == "draft" and not row["balanced"]
        ],
    }
