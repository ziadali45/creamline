"""Journal analytics for one accounting period.

The register lists entries with balance state and the trial balance
totals posted lines by account; this is the period computation
behind them. The cohort is every entry whose accounting date falls
in the period, status as it stands, so draft and void work stays
visible beside what posted instead of vanishing from the
denominator. Posted value is the debit total of balanced lines,
manual and correction sources are stated as a share of both count
and value because a period carried by hand-posted corrections reads
differently from one carried by accruals, and account concentration
names the single account and entry the period leans on. Backlog is
draft plus approved work still unposted at the period end, aged
from its accounting date. Gaps as ``None``: no approval or posting
timestamp, approver, or chart-of-accounts type is recorded, so
approval lag, approver concentration, and asset-versus-expense mix
are undeterminable rather than inferred from account names.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_finance_close import account_totals, line_totals, lines_by_entry
from creamline.store_api import Store
from creamline.summaries import count_by, distribution, period_report, period_rows, ratio_bp_or_none
from creamline.units import date_of, delta_bp, period_bounds, previous_period

_BASIS = {
    "cohort": "entries dated in period, status as stands; void stays in the denominator",
    "posted_value": "debit cents of posted entries; balanced, so credits equal it",
    "backlog": "draft and approved entries dated in period, aged to the period end",
    "accounts": "posted lines only, aggregated by the trial-balance account totals",
    "gaps": "approval/posting time, approver, account type None, unrecorded",
}
_HAND_SOURCES = ("manual", "correction")


def _counts(rows: list[Record], field: str) -> dict[str, int]:
    return dict(sorted(count_by(rows, field).items()))


def _top(pairs: dict[str, int], whole: int) -> dict[str, object] | None:
    if not pairs:
        return None
    name, cents = sorted(pairs.items(), key=lambda item: (-item[1], item[0]))[0]
    return {"name": name, "cents": cents, "share_bp": ratio_bp_or_none(cents, whole)}


def _values(entries: list[Record], grouped: dict[str, list[Record]]) -> dict[str, int]:
    return {str(e["code"]): line_totals(grouped[str(e["code"])])[0] for e in entries}


def _headline(
    entries: list[Record], grouped: dict[str, list[Record]]
) -> tuple[int, int, int | None]:
    """Posted count, value total, and hand-posted value share."""
    values = _values(entries, grouped)
    total = sum(values.values())
    hand = sum(values[str(e["code"])] for e in entries if str(e["source"]) in _HAND_SOURCES)
    return len(entries), total, ratio_bp_or_none(hand, total)


def _posted_figures(entries: list[Record], grouped: dict[str, list[Record]]) -> dict[str, object]:
    """Value, source mix, and concentration of the posted subset."""
    values = _values(entries, grouped)
    total = sum(values.values())
    hand = [e for e in entries if str(e["source"]) in _HAND_SOURCES]
    hand_value = sum(values[str(e["code"])] for e in hand)
    ranked = sorted(values.values(), reverse=True)
    days = _counts(entries, "posted_on")
    busiest = sorted(days.items(), key=lambda item: (-item[1], item[0]))[:1]
    return {
        "entries": len(entries),
        "value_cents": distribution(values.values()),
        "lines_per_entry": distribution(len(grouped[str(e["code"])]) for e in entries),
        "by_source": _counts(entries, "source"),
        "manual_or_correction": {
            "entries": len(hand),
            "entry_share_bp": ratio_bp_or_none(len(hand), len(entries)),
            "value_cents": hand_value,
            "value_share_bp": ratio_bp_or_none(hand_value, total),
        },
        "top_entry": _top(values, total),
        "top_two_share_bp": ratio_bp_or_none(sum(ranked[:2]), total),
        "posting_days": {
            "active_days": len(days),
            "busiest_day": busiest[0][0] if busiest else None,
            "busiest_entries": busiest[0][1] if busiest else 0,
            "weekend_entries": sorted(
                str(e["code"])
                for e in entries
                if (day := date_of(e["posted_on"])) is not None and day.weekday() >= 5
            ),
        },
    }


def _account_figures(posted: list[Record], grouped: dict[str, list[Record]]) -> dict[str, object]:
    """Concentration and direction of posted account totals."""
    subset = {str(e["code"]): grouped[str(e["code"])] for e in posted}
    accounts = account_totals(subset)
    debit = {name: totals["debit_cents"] for name, totals in accounts.items()}
    credit = {name: totals["credit_cents"] for name, totals in accounts.items()}
    nets = {name: debit[name] - credit[name] for name in accounts}
    incidence: dict[str, int] = {}
    both_sides: list[str] = []
    for entry in posted:
        lines = subset[str(entry["code"])]
        for account in {str(line["account"]) for line in lines}:
            incidence[account] = incidence.get(account, 0) + 1
        debited = {str(line["account"]) for line in lines if int(line["debit_cents"] or 0)}
        credited = {str(line["account"]) for line in lines if int(line["credit_cents"] or 0)}
        if debited & credited:
            both_sides.append(str(entry["code"]))
    return {
        "distinct": len(accounts),
        "debit_cents": sum(debit.values()),
        "credit_cents": sum(credit.values()),
        "balanced": sum(debit.values()) == sum(credit.values()),
        "top_debit": _top({k: v for k, v in debit.items() if v}, sum(debit.values())),
        "top_credit": _top({k: v for k, v in credit.items() if v}, sum(credit.values())),
        "debit_only": sum(1 for name in accounts if debit[name] and not credit[name]),
        "credit_only": sum(1 for name in accounts if credit[name] and not debit[name]),
        "both_sides": sum(1 for name in accounts if debit[name] and credit[name]),
        "net_debit": sum(1 for net in nets.values() if net > 0),
        "net_credit": sum(1 for net in nets.values() if net < 0),
        "net_zero": sum(1 for net in nets.values() if net == 0),
        "repeat_accounts": sorted(name for name, seen in incidence.items() if seen >= 2),
        "max_entries_per_account": max(incidence.values(), default=0),
        "same_account_both_sides_entries": sorted(both_sides),
    }


def _backlog_figures(
    entries: list[Record], grouped: dict[str, list[Record]], period: str
) -> dict[str, object]:
    """Unposted draft/approved work: balance state, gap, and age."""
    _start, end = period_bounds(period)
    balanced: list[str] = []
    gaps: list[int] = []
    too_few: list[str] = []
    ages: dict[str, int] = {}
    debit_total = 0
    balanced_value = 0
    for entry in entries:
        code = str(entry["code"])
        lines = grouped[code]
        debits, credits = line_totals(lines)
        debit_total += debits
        if len(lines) < 2:
            too_few.append(code)
        if debits == credits and len(lines) >= 2:
            balanced.append(code)
            balanced_value += debits
        else:
            gaps.append(abs(debits - credits))
        dated = date_of(entry["posted_on"])
        ages[code] = (end - dated).days if dated else 0
    return {
        "entries": len(entries),
        "by_status": _counts(entries, "status"),
        "debit_cents": debit_total,
        "balanced_entries": sorted(balanced),
        "balanced_value_cents": balanced_value,
        "unbalanced_gap_cents": distribution(gaps),
        "too_few_lines": sorted(too_few),
        "days_to_period_end": distribution(ages.values()),
        "over_7_days": sorted(code for code, age in ages.items() if age > 7),
    }


def _previous_figures(
    store: Store, period: str, current: tuple[int, int, int | None]
) -> dict[str, object]:
    """Posted headline of the prior period and the movement from it."""
    prior = previous_period(period)
    entries = period_rows(store, "journal_entry", "posted_on", prior, only_statuses=("posted",))
    grouped = lines_by_entry(store, [str(e["code"]) for e in entries])
    count, total, share = _headline(entries, grouped)
    now_count, now_total, now_share = current
    return {
        "period": prior,
        "posted_entries": count,
        "posted_value_cents": total,
        "manual_or_correction_value_share_bp": share,
        "posted_entries_delta": now_count - count,
        "posted_value_delta_cents": now_total - total,
        "posted_value_delta_bp": delta_bp(now_total, total),
        "manual_or_correction_share_delta_bp": (
            now_share - share if share is not None and now_share is not None else None
        ),
    }


def journal_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Journal cohort, posted concentration, accounts, and backlog."""
    period_bounds(period)
    entries = period_rows(store, "journal_entry", "posted_on", period)
    grouped = lines_by_entry(store, [str(e["code"]) for e in entries])
    posted = [e for e in entries if e["status"] == "posted"]
    backlog = [e for e in entries if e["status"] in ("draft", "approved")]
    posted_figures = _posted_figures(posted, grouped)
    return period_report(
        period,
        basis=_BASIS,
        cohort={
            "entries": len(entries),
            "by_status": _counts(entries, "status"),
            "by_source": _counts(entries, "source"),
            "posted_share_bp": ratio_bp_or_none(len(posted), len(entries)),
            "void_share_bp": ratio_bp_or_none(
                sum(1 for e in entries if e["status"] == "void"), len(entries)
            ),
        },
        posted=posted_figures,
        accounts=_account_figures(posted, grouped),
        backlog=_backlog_figures(backlog, grouped, period),
        previous=_previous_figures(store, period, _headline(posted, grouped)),
        gaps={
            "approval_lag_days": None,
            "approver_concentration": None,
            "account_type_mix": None,
        },
    )
