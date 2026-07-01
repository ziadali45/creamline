"""Bank reconciliation, statement-line, VAT, and close analytics.

The reconciliation cohort is live records naming the period, void
apart; unexplained cents recomputed from items as they stand now, so
an item voided after completion surfaces instead of the completed
status being taken on trust. Statement lines are the booked-in-
period cohort, match rate over lines not ignored; unmatched ageing
covers every line still unmatched at period end, carried-in
included. VAT states the return naming the period beside returns
filed inside it. Gaps ``None``: no item cleared date, VAT taxable
base, close reopening count, or reconciliation reviewer recorded.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_finance import vat_net_cents
from creamline.domain_finance_close import explained_cents, unexplained_cents
from creamline.errors import conflict
from creamline.report_envelope import analytics_report
from creamline.store_api import Store
from creamline.summaries import (
    code_list,
    count_where,
    distribution,
    grouped_by,
    in_period,
    ordered_by,
    ratio_bp_or_none,
    records_by_code,
    share_of,
    sorted_codes,
    sorted_counts,
    sum_by,
)
from creamline.units import date_of, delta_bp, period_bounds, previous_period

_RECONCILIATION_BASIS = {
    "reconciliations": "live records naming the period; items recorded or cleared as they stand",
    "bank_lines": "booked in period; unmatched ageing is every line unmatched at period end",
    "vat": "return naming the period beside returns filed inside it; net output minus input",
    "close": "close record naming the period; lag is closed_on minus period end",
}


_RECONCILIATION_GAPS = {
    "item_cleared_lag_days": None,
    "vat_taxable_base_cents": None,
    "close_reopen_count": None,
    "reconciliation_reviewer": None,
}


def _largest(totals: dict[str, int], whole: int) -> dict[str, object] | None:
    if not totals:
        return None
    name = max(sorted(totals), key=lambda key: totals[key])
    return {"name": name, "cents": totals[name], "share_bp": ratio_bp_or_none(totals[name], whole)}


def _live_items(store: Store) -> dict[str, list[Record]]:
    return grouped_by(
        store.all_records("reconciling_item"),
        "reconciliation",
        where=lambda item: item["status"] in ("recorded", "cleared"),
    )


def _rec_headline(recs: list[Record], items: dict[str, list[Record]]) -> tuple[int, int, int]:
    live = [row for row in recs if row["status"] != "void"]
    completed = count_where(live, "status", "completed")
    explained = sum(explained_cents(items.get(str(row["code"]), [])) for row in live)
    return len(live), completed, explained


def _reconciliation_figures(
    store: Store, period: str, reconciliation_end: date
) -> dict[str, object]:
    items = _live_items(store)
    all_recs = store.all_records("bank_reconciliation")
    cohort = [row for row in all_recs if str(row["period"]) == period]
    live = [row for row in cohort if row["status"] != "void"]
    live_items = [item for row in live for item in items.get(str(row["code"]), [])]
    unexplained = {
        str(r["code"]): unexplained_cents(r, items.get(str(r["code"]), [])) for r in live
    }
    lags = [
        (reconciled - reconciliation_end).days
        for row in live
        if row["status"] == "completed" and (reconciled := date_of(row["reconciled_on"]))
    ]
    completed_accounts = {str(r["account_name"]) for r in live if r["status"] == "completed"}
    gross_by_kind = sum_by(live_items, "kind", lambda i: abs(int(str(i["amount_cents"] or 0))))
    gross = sum(gross_by_kind.values())
    cleared = [item for item in live_items if item["status"] == "cleared"]
    cleared_abs = sum(abs(int(item["amount_cents"] or 0)) for item in cleared)
    stale = {
        str(item["code"]): (reconciliation_end - expected).days
        for item in live_items
        if item["status"] == "recorded"
        and (expected := date_of(item["expected_clear_on"])) is not None
        and expected <= reconciliation_end
    }
    undated = [
        str(item["code"])
        for item in live_items
        if item["status"] == "recorded" and not item["expected_clear_on"]
    ]
    diffs = [
        int(r["statement_balance_cents"] or 0) - int(r["book_balance_cents"] or 0) for r in live
    ]
    prior = previous_period(period)
    prior_live, prior_done, prior_explained = _rec_headline(
        [row for row in all_recs if str(row["period"]) == prior], items
    )
    live_count, done_count, explained_total = _rec_headline(cohort, items)
    previous = {
        "period": prior, "live": prior_live, "completed": prior_done,
        "explained_cents": prior_explained, "live_delta": live_count - prior_live,
        "completed_delta": done_count - prior_done,
        "explained_delta_cents": explained_total - prior_explained,
    }  # fmt: skip
    return {
        "reconciliations": live_count,
        "void": len(cohort) - live_count,
        "by_status": sorted_counts(live, "status"),
        "by_account": sorted_counts(live, "account_name"),
        "completion_share_bp": ratio_bp_or_none(done_count, live_count),
        "explained_cents": explained_total,
        "unexplained_abs_cents": sum(abs(value) for value in unexplained.values()),
        "unexplained_entries": sorted(code for code, value in unexplained.items() if value),
        "statement_minus_book_cents": distribution(diffs),
        "reconciled_lag_days": distribution(lags),
        "accounts_without_completed": sorted(
            {str(r["account_name"]) for r in live} - completed_accounts
        ),
        "items": {
            "entries": len(live_items),
            "by_kind": sorted_counts(live_items, "kind"),
            "by_status": sorted_counts(live_items, "status"),
            "signed_by_kind": dict(sorted(sum_by(live_items, "kind", "amount_cents").items())),
            "gross_abs_cents": gross,
            "top_kind_by_abs": _largest(gross_by_kind, gross),
            "cleared_share_bp": share_of(cleared, live_items),
            "cleared_abs_share_bp": ratio_bp_or_none(cleared_abs, gross),
            "stale_recorded": sorted(stale),
            "stale_days": distribution(stale.values()),
            "no_expected_date": sorted(undated),
        },
        "previous": previous,
    }


def _bank_figures(store: Store, period: str, reconciliation_end: date) -> dict[str, object]:
    lines = store.all_records("bank_transaction")
    cohort = in_period(lines, "booked_on", period)
    amounts = {str(row["code"]): int(row["amount_cents"] or 0) for row in cohort}
    matched = [row for row in cohort if row["status"] == "matched"]
    payments = records_by_code(store, "payment")
    lags = []
    for row in matched:
        payment = payments.get(str(row["payment"] or ""))
        booked, paid = date_of(row["booked_on"]), date_of(payment["paid_on"]) if payment else None
        if booked and paid:
            lags.append((booked - paid).days)
    unmatched_cohort = [row for row in cohort if row["status"] == "unmatched"]
    ageing = {
        str(row["code"]): (reconciliation_end - booked).days
        for row in lines
        if row["status"] == "unmatched"
        and (booked := date_of(row["booked_on"])) is not None
        and booked <= reconciliation_end
    }
    by_amount = grouped_by(cohort, lambda row: str(int(row["amount_cents"] or 0)))
    oldest = max(sorted(ageing), key=lambda code: ageing[code], default=None)
    return {
        "lines": len(cohort),
        "by_status": sorted_counts(cohort, "status"),
        "inflow_cents": distribution(value for value in amounts.values() if value > 0),
        "outflow_abs_cents": distribution(-value for value in amounts.values() if value < 0),
        "net_cents": sum(amounts.values()),
        "matched_cents": sum(amounts[str(row["code"])] for row in matched),
        "match_share_bp": ratio_bp_or_none(
            len(matched), sum(1 for row in cohort if row["status"] != "ignored")
        ),
        "matched_lag_days": distribution(lags),
        "unmatched_cohort": {
            "lines": len(unmatched_cohort),
            "net_cents": sum(amounts[str(row["code"])] for row in unmatched_cohort),
        },
        "unmatched_ageing_days": distribution(ageing.values()),
        "unmatched_over_30_days": sorted(code for code, age in ageing.items() if age > 30),
        "oldest_unmatched": {"code": oldest, "days": ageing[oldest]} if oldest else None,
        "duplicate_amounts": [
            {"amount_cents": int(amount), "codes": sorted_codes(reconciliation_rows)}
            for amount, reconciliation_rows in sorted(
                by_amount.items(), key=lambda item: int(item[0])
            )
            if len(reconciliation_rows) >= 2
        ],
    }


def _return_for_period(reconciliation_rows: list[Record], period: str) -> Record | None:
    live = [r for r in reconciliation_rows if str(r["period"]) == period and r["status"] != "void"]
    if len(live) > 1:
        codes = ", ".join(sorted_codes(live))
        raise conflict("vat_period_multiple", f"period {period} has live returns {codes}")
    return live[0] if live else None


def _vat_figures(store: Store, period: str, reconciliation_end: date) -> dict[str, object]:
    reconciliation_rows = store.all_records("vat_return")
    current = _return_for_period(reconciliation_rows, period)
    prior = previous_period(period)
    previous = _return_for_period(reconciliation_rows, prior)
    filed = ordered_by(
        [
            r
            for r in reconciliation_rows
            if r["status"] == "filed" and str(r["filed_on"] or "").startswith(period)
        ],
        "filed_on",
    )

    def share(row: Record | None) -> int | None:
        if row is None:
            return None
        return ratio_bp_or_none(int(row["input_tax_cents"] or 0), int(row["output_tax_cents"] or 0))

    current_net = vat_net_cents(current) if current else None
    previous_net = vat_net_cents(previous) if previous else None
    current_share, previous_share = share(current), share(previous)
    filed_on = date_of(current["filed_on"]) if current else None
    both_nets = current_net is not None and previous_net is not None
    both_shares = current_share is not None and previous_share is not None
    net = current_net or 0
    position = "payable" if net > 0 else "reclaim" if net < 0 else "settled"
    for_period = {
        "code": str(current["code"]), "status": str(current["status"]),
        "output_tax_cents": int(current["output_tax_cents"] or 0),
        "input_tax_cents": int(current["input_tax_cents"] or 0),
        "net_cents": current_net, "position": position,
        "input_share_bp": current_share, "filed_on": current["filed_on"],
        "filed_lag_days": (filed_on - reconciliation_end).days if filed_on else None,
    } if current else None  # fmt: skip
    previous_figures = {
        "period": prior, "code": str(previous["code"]) if previous else None,
        "net_cents": previous_net, "input_share_bp": previous_share,
        "net_delta_cents": net - (previous_net or 0) if both_nets else None,
        "net_delta_bp": delta_bp(net, previous_net or 0) if both_nets else None,
        "input_share_delta_bp": (
            (current_share or 0) - (previous_share or 0) if both_shares else None
        ),
    }  # fmt: skip
    return {
        "for_period": for_period,
        "filed_in_period": {
            "returns": len(filed),
            "codes": code_list(filed),
            "net_cents": sum(vat_net_cents(row) for row in filed),
        },
        "previous_for_period": previous_figures,
    }


def _close_figures(store: Store, period: str, reconciliation_end: date) -> dict[str, object]:
    reconciliation_rows = {str(row["period"]): row for row in store.all_records("period_close")}
    prior_period = previous_period(period)
    current, prior = reconciliation_rows.get(period), reconciliation_rows.get(prior_period)
    prior_end = period_bounds(prior_period)[1]

    def lag(row: Record | None, period_end: date) -> int | None:
        closed = date_of(row["closed_on"]) if row else None
        return (closed - period_end).days if closed else None

    current_lag, prior_lag = lag(current, reconciliation_end), lag(prior, prior_end)
    return {
        "status": str(current["status"]) if current else "not_started",
        "closed_on": current["closed_on"] if current else None,
        "lag_days": current_lag,
        "notes_recorded": bool(current and current["notes"]),
        "previous": {
            "period": prior_period,
            "status": str(prior["status"]) if prior else "not_started",
            "closed_on": prior["closed_on"] if prior else None,
            "lag_days": prior_lag,
        },
        "lag_delta_days": (
            current_lag - prior_lag if current_lag is not None and prior_lag is not None else None
        ),
    }


def reconciliation_analytics_report(store: Store, period: str) -> dict[str, object]:
    """Reconciliation proof, statement matching, VAT, and close lag."""
    _reconciliation_start, reconciliation_end = period_bounds(period)
    reconciliation_sections: dict[str, object] = {
        "bank_reconciliation": _reconciliation_figures(store, period, reconciliation_end),
        "bank_lines": _bank_figures(store, period, reconciliation_end),
        "vat": _vat_figures(store, period, reconciliation_end),
        "period_close": _close_figures(store, period, reconciliation_end),
    }
    return analytics_report(
        period, _RECONCILIATION_BASIS, reconciliation_sections, gaps=dict(_RECONCILIATION_GAPS)
    )
