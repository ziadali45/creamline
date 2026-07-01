"""Collection analytics: ageing migration and dunning effectiveness.

Balances derive from dated allocation (``invoice_allocations``): snapshots hold only
aggregate bucket cents, so no stored row can feed a migration matrix. Promise lateness
proxies fulfilment by invoice settlement (no kept date is stored); kept promises on
unsettled invoices count apart. Write-off recovery counts payments after
``proposed_on`` (no approval date exists), capped at the write-off amount. Credit
holds store no released date, so releases state holds placed in the period.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_finance_ageing import (
    BUCKET_FIELDS,
    invoice_allocations,
    outstanding_as_of,
    settlement_dates,
)
from creamline.domain_payment_plans import instalment_fulfilment_dates
from creamline.store_api import Store
from creamline.summaries import (
    count_where,
    distinct_of,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    records_by_code,
    sum_by,
)
from creamline.units import date_of, period_bounds
from creamline.units import int_field as _cents

BUCKETS = tuple(field.removesuffix("_cents") for field in BUCKET_FIELDS)
_Matrix = dict[str, dict[str, dict[str, int]]]


def _window(collection_rows: list[Record], field: str, period: str) -> tuple[int, int]:
    inside = [row for row in collection_rows if str(row[field]).startswith(period)]
    return len(inside), sum(_cents(row, "amount_cents") for row in inside)


def ageing_migration_report(store: Store, period: str) -> dict[str, object]:
    """Bucket migration from the day before the period to its end.

    Cells carry counts with from/to cents; roll and cure rates are from-cents
    weighted per opening bucket: worse versus better bucket or settled.
    """
    collection_start, collection_end = period_bounds(period)
    opening = collection_start - timedelta(days=1)
    invoices, payments, credits = invoice_allocations(store)
    matrix: _Matrix = {label: {} for label in (*BUCKETS, "new", "settled")}
    for invoice in invoices:
        code = str(invoice["code"])
        own_payments, own_credits = payments.get(code, []), credits.get(code, [])
        before = outstanding_as_of(invoice, own_payments, own_credits, opening)
        after = outstanding_as_of(invoice, own_payments, own_credits, collection_end)
        if after is None:
            continue
        from_label, from_cents = before if before is not None else ("new", 0)
        cell = matrix[from_label].setdefault(after[0], dict(invoices=0, from_cents=0, to_cents=0))
        cell["invoices"] += 1
        cell["from_cents"] += from_cents
        cell["to_cents"] += after[1]

    def cells_cents(from_label: str, to_labels: tuple[str, ...], field: str) -> int:
        collection_cells = matrix[from_label]
        return sum(collection_cells[to][field] for to in to_labels if to in collection_cells)

    opening_totals = {
        label: cells_cents(label, (*BUCKETS, "settled"), "from_cents") for label in BUCKETS
    }
    closing_totals = {
        label: sum(cells_cents(source, (label,), "to_cents") for source in matrix)
        for label in BUCKETS
    }
    roll_rates = []
    for index, label in enumerate(BUCKETS):
        whole = opening_totals[label]
        worse = cells_cents(label, BUCKETS[index + 1 :], "from_cents")
        cured = cells_cents(label, (*BUCKETS[:index], "settled"), "from_cents")
        stayed = cells_cents(label, (label,), "from_cents")
        row: dict[str, object] = {"bucket": label, "opening_cents": whole}
        row.update(roll_bp=ratio_bp_or_none(worse, whole), cure_bp=ratio_bp_or_none(cured, whole))
        row["stayed_bp"] = ratio_bp_or_none(stayed, whole)
        roll_rates.append(row)
    paid_count, collected = _window(
        [r for collection_rows in payments.values() for r in collection_rows], "paid_on", period
    )
    credit_count, credited = _window(
        [r for collection_rows in credits.values() for r in collection_rows], "issued_on", period
    )
    new_overdue = [
        matrix[source][to]
        for source in ("new", "current", "settled")
        for to in BUCKETS[1:]
        if to in matrix[source]
    ]
    collection_figures: dict[str, object] = {
        "from_date": opening.isoformat(),
        "to_date": collection_end.isoformat(),
    }
    collection_figures["basis"] = "derived allocation; snapshot entities hold aggregates only"
    collection_figures.update(
        opening_buckets_cents=opening_totals, closing_buckets_cents=closing_totals
    )
    collection_figures.update(opening_total_cents=sum(opening_totals.values()), matrix=matrix)
    collection_figures.update(
        closing_total_cents=sum(closing_totals.values()), roll_rates=roll_rates
    )
    collection_figures.update(new_overdue_invoices=sum(c["invoices"] for c in new_overdue))
    collection_figures.update(new_overdue_cents=sum(c["to_cents"] for c in new_overdue))
    collection_figures.update(collected_payments=paid_count, collected_cents=collected)
    collection_figures.update(credits_issued=credit_count, credits_issued_cents=credited)
    return period_report(period, **collection_figures)


def _notice_row(
    level: int, collection_rows: list[Record], settled: dict[str, date | None]
) -> dict[str, object]:
    lags = []
    for row in collection_rows:
        done, sent = settled.get(str(row["invoice"])), date_of(row["sent_on"])
        if done is not None and sent is not None and done >= sent:
            lags.append((done - sent).days)
    collection_result: dict[str, object] = {"level": level, "notices": len(collection_rows)}
    collection_result.update(invoices=distinct_of(collection_rows, "invoice"))
    collection_result.update(fees_cents=sum(_cents(row, "fee_cents") for row in collection_rows))
    collection_result.update(
        settled_after_notice=len(lags), mean_days_to_settlement=distribution(lags)["mean"]
    )
    for window in (7, 14, 30):
        hits = sum(1 for lag in lags if lag <= window)
        collection_result[f"paid_in_full_within_{window}_days"] = hits
        collection_result[f"paid_in_full_within_{window}_days_bp"] = ratio_bp_or_none(
            hits, len(collection_rows)
        )
    return collection_result


def _promise_section(
    collection_rows: list[Record], settled: dict[str, date | None]
) -> dict[str, object]:
    statuses = grouped_by(collection_rows, "status")
    kept_rows = statuses.get("kept", [])
    kept, broken = len(kept_rows), len(statuses.get("broken", []))
    late, unknown = [], 0
    for row in kept_rows:
        done, promised = settled.get(str(row["invoice"])), date_of(row["promised_on"])
        if done is not None and promised is not None:
            late.append(max(0, (done - promised).days))
        else:
            unknown += 1
    collection_section: dict[str, object] = {
        "promises": len(collection_rows),
        "kept": kept,
        "broken": broken,
    }
    collection_section.update(
        cancelled=len(statuses.get("cancelled", [])), live=len(statuses.get("promised", []))
    )
    collection_section.update(kept_bp=ratio_bp_or_none(kept, kept + broken))
    collection_section.update(broken_bp=ratio_bp_or_none(broken, kept + broken))
    collection_section.update(
        mean_days_late_kept=distribution(late)["mean"], kept_without_settlement=unknown
    )
    collection_section["promised_cents"] = sum(
        _cents(row, "amount_cents") for row in collection_rows
    )
    return collection_section


def _plan_section(store: Store, period: str) -> dict[str, object]:
    due = period_rows(store, "plan_instalment", "due_on", period)
    fulfilled = instalment_fulfilment_dates(store)
    classes: dict[str, list[int]] = {"on_time": [], "late": [], "missed": [], "waived": []}
    unknown_paid = 0
    for row in due:
        when, due_on = fulfilled.get(str(row["code"])), date_of(row["due_on"])
        if row["status"] == "waived":
            classes["waived"].append(0)
        elif when is not None and due_on is not None and when <= due_on:
            classes["on_time"].append(0)
        elif when is not None and due_on is not None:
            classes["late"].append((when - due_on).days)
        elif row["status"] == "paid":
            unknown_paid += 1
        else:
            classes["missed"].append(0)
    decided = sum(len(classes[name]) for name in ("on_time", "late", "missed"))
    collection_section: dict[str, object] = {"instalments_due": len(due)}
    collection_section.update(
        paid_without_payment_record=unknown_paid,
        mean_days_late=distribution(classes["late"])["mean"],
    )
    for name, days in classes.items():
        collection_section[name] = len(days)
        if name != "waived":
            collection_section[f"{name}_bp"] = ratio_bp_or_none(len(days), decided)
    return collection_section


def _write_off_section(
    collection_rows: list[Record], payments: dict[str, list[Record]]
) -> dict[str, object]:
    approved = [row for row in collection_rows if row["status"] in ("approved", "recovered")]
    approved_cents = sum(_cents(row, "amount_cents") for row in approved)
    recovery = 0
    for row in approved:
        proposed = date_of(row["proposed_on"]) or date.max
        paid_after = sum(
            _cents(payment, "amount_cents")
            for payment in payments.get(str(row["invoice"]), [])
            if (date_of(payment["paid_on"]) or date.min) > proposed
        )
        recovery += min(_cents(row, "amount_cents"), paid_after)
    collection_section: dict[str, object] = {
        "proposed": len(collection_rows),
        "approved": len(approved),
    }
    collection_section.update(
        proposed_cents=sum(_cents(row, "amount_cents") for row in collection_rows)
    )
    collection_section.update(approved_cents=approved_cents, recovery_cents=recovery)
    collection_section.update(recovered=count_where(collection_rows, "status", "recovered"))
    collection_section.update(rejected=count_where(collection_rows, "status", "rejected"))
    collection_section["recovery_bp"] = ratio_bp_or_none(recovery, approved_cents)
    return collection_section


def _dso_row(code: str, name: object, invoiced: int, owed: int, days: int) -> dict[str, object]:
    row: dict[str, object] = {"customer": code, "name": name, "invoiced_cents": invoiced}
    row.update(outstanding_cents=owed, dso_days=owed * days // invoiced)
    return row


def dunning_effectiveness_report(store: Store, period: str) -> dict[str, object]:
    """Notice conversion, promises, plans, write-offs, holds, and DSO.

    DSO is derived outstanding at period end over net invoiced
    in the period (current amount, after issued credits) times
    days in the period, floor-divided; slowest five customers
    with period invoicing are named.
    """
    collection_start, collection_end = period_bounds(period)
    days = (collection_end - collection_start).days + 1
    invoices, payments, credits = invoice_allocations(store)
    settled = settlement_dates(invoices, payments, credits)
    notices = period_rows(
        store, "dunning_notice", "sent_on", period, only_statuses=("sent", "acknowledged")
    )
    by_level = grouped_by(notices, "level")
    outstanding_by: dict[str, int] = {}
    overdue_by: dict[str, int] = {}
    for invoice in invoices:
        code = str(invoice["code"])
        state = outstanding_as_of(
            invoice, payments.get(code, []), credits.get(code, []), collection_end
        )
        if state is None or state[0] not in BUCKETS:
            continue
        customer = str(invoice["customer"])
        outstanding_by[customer] = outstanding_by.get(customer, 0) + state[1]
        if state[0] != "current":
            overdue_by[customer] = overdue_by.get(customer, 0) + state[1]
    invoiced_rows = [
        r for r in invoices if str(r["issued_on"]).startswith(period) and r["status"] != "void"
    ]
    invoiced_by = sum_by(invoiced_rows, "customer", "amount_cents")
    customers = records_by_code(store, "customer")
    dso_rows = sorted(
        (
            _dso_row(
                code,
                customers[code]["name"] if code in customers else None,
                amount,
                outstanding_by.get(code, 0),
                days,
            )
            for code, amount in invoiced_by.items()
            if amount > 0
        ),
        key=lambda row: (
            -int(str(row["dso_days"])),
            -int(str(row["outstanding_cents"])),
            str(row["customer"]),
        ),
    )
    holds = store.all_records("credit_hold")
    placed = [row for row in holds if str(row["placed_on"]).startswith(period)]
    collection_held = {str(row["customer"]) for row in holds if row["status"] == "active"}
    unfinanced = {code: cents for code, cents in outstanding_by.items() if code not in invoiced_by}
    invoiced_cents, outstanding_cents = sum(invoiced_by.values()), sum(outstanding_by.values())
    credit_holds: dict[str, object] = {
        "placed_in_period": len(placed),
        "held_customers": len(collection_held),
    }
    credit_holds.update(active=count_where(holds, "status", "active"))
    credit_holds.update(placed_in_period_released=count_where(placed, "status", "released"))
    credit_holds.update(
        held_outstanding_cents=sum(outstanding_by.get(code, 0) for code in collection_held)
    )
    credit_holds.update(held_overdue_cents=sum(overdue_by.get(code, 0) for code in collection_held))
    dso: dict[str, object] = {"days_in_period": days, "invoiced_cents": invoiced_cents}
    dso.update(outstanding_cents=outstanding_cents, slowest_customers=dso_rows[:5])
    dso["dso_days"] = outstanding_cents * days // invoiced_cents if invoiced_cents else None
    dso.update(outstanding_without_period_invoicing_customers=len(unfinanced))
    dso.update(outstanding_without_period_invoicing_cents=sum(unfinanced.values()))
    collection_figures: dict[str, object] = {"basis": "derivations stated in module docstring"}
    collection_figures["notices_by_level"] = [
        _notice_row(level, by_level.get(str(level), []), settled) for level in (1, 2, 3, 4)
    ]
    collection_figures["promises"] = _promise_section(
        period_rows(store, "payment_promise", "promised_on", period), settled
    )
    collection_figures["plan_adherence"] = _plan_section(store, period)
    write_offs = period_rows(store, "bad_debt_write_off", "proposed_on", period)
    collection_figures.update(
        write_offs=_write_off_section(write_offs, payments), credit_holds=credit_holds, dso=dso
    )
    return period_report(period, **collection_figures)
