"""Collection dunning sections: notices, promises, plans, write-offs, DSO rows."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_payment_plans import instalment_fulfilment_dates
from creamline.store_api import Store
from creamline.summaries import (
    count_where,
    distinct_of,
    distribution,
    grouped_by,
    period_rows,
    ratio_bp_or_none,
)
from creamline.units import date_of
from creamline.units import int_field as _cents


def notice_row(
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


def promise_section(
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
    collection_section: dict[str, object] = {"promises": len(collection_rows),
        "kept": kept, "broken": broken,}  # fmt: skip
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


def plan_section(store: Store, period: str) -> dict[str, object]:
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


def write_off_section(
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


def dso_row(code: str, name: object, invoiced: int, owed: int, days: int) -> dict[str, object]:
    row: dict[str, object] = {"customer": code, "name": name, "invoiced_cents": invoiced}
    row.update(outstanding_cents=owed, dso_days=owed * days // invoiced)
    return row
