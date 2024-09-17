"""Market domain rules: subscription box cadence and sales totals.

Sending a subscription box is one transaction: the box record is
created at the plan price, boxes_sent increments, and next_box_on
advances by the plan interval from the scheduled date so cadence
does not drift. Paused or cancelled subscriptions send nothing,
and a box cannot go out before its scheduled date.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.summaries import merged_summary
from creamline.units import date_of

if TYPE_CHECKING:
    from creamline.store import Store


def subscriptions_due(store: Store, on: date) -> list[dict[str, object]]:
    """Active subscriptions whose next box is due on or before a date."""
    due: list[dict[str, object]] = [
        {
            "code": row["code"],
            "customer": row["customer"],
            "plan": row["plan"],
            "next_box_on": row["next_box_on"],
            "boxes_sent": row["boxes_sent"],
        }
        for row in store.all_records("subscription", filters={"status": "active"})
        if str(row["next_box_on"]) <= on.isoformat()
    ]
    return sorted(due, key=lambda row: (str(row["next_box_on"]), str(row["code"])))


def send_box(store: Store, code: str, actor: str, on: date) -> Record:
    """Pack and send the due box for one subscription, atomically."""
    with store.transaction():
        subscription = store.get("subscription", code)
        if subscription["status"] != "active":
            raise conflict(
                "subscription_not_active",
                f"subscription {code!r} is {subscription['status']}; "
                "only active subscriptions send boxes",
            )
        scheduled = date_of(subscription["next_box_on"]) or on
        if on < scheduled:
            raise conflict(
                "box_not_due",
                f"subscription {code!r} next box is scheduled {scheduled}, not due on {on}",
            )
        plan = store.get("subscription_plan", str(subscription["plan"]))
        sent = int(subscription["boxes_sent"] or 0) + 1
        box = store.create(
            "subscription_box",
            f"{code}-box-{sent}",
            {
                "subscription": code,
                "packed_on": on.isoformat(),
                "units": plan["units_per_box"],
                "price_cents": plan["price_cents"],
            },
            actor,
        )
        store.adjust(
            "subscription",
            code,
            {
                "boxes_sent": sent,
                "next_box_on": (
                    scheduled + timedelta(days=int(plan["interval_days"] or 0))
                ).isoformat(),
            },
            actor,
            action="box_sent",
            detail=str(box["code"]),
        )
        return box


def market_summary(store: Store, today: date) -> dict[str, object]:
    sales = store.all_records("market_sale", filters={"status": "recorded"})
    by_method: dict[str, int] = {}
    by_stall: dict[str, int] = {}
    for row in sales:
        total = int(row["units"] or 0) * int(row["unit_price_cents"] or 0)
        by_method[str(row["payment_method"])] = by_method.get(str(row["payment_method"]), 0) + total
        by_stall[str(row["stall"])] = by_stall.get(str(row["stall"]), 0) + total
    due = subscriptions_due(store, today)
    return merged_summary(
        store,
        {
            "market_sales_cents": sum(by_method.values()),
            "sales_by_method_cents": by_method,
            "sales_by_stall_cents": by_stall,
            "subscriptions_due": due,
            "subscriptions_due_count": len(due),
            "box_revenue_cents": sum(
                int(row["price_cents"] or 0) for row in store.all_records("subscription_box")
            ),
        },
        stalls="market_stall",
        subscriptions="subscription",
        boxes="subscription_box",
    )


def subscription_retention(store: Store, today: date) -> dict[str, object]:
    """Cheese-club retention: status mix, churn, monthly revenue.

    Monthly revenue annualises each active subscription's plan
    price over its interval (price x 30 / interval days, floored
    per subscription). Churn is cancelled over every subscription
    ever started, in basis points. Cohorts count starts by month
    so a shrinking intake is visible before churn moves.
    """
    subscriptions = store.all_records("subscription")
    plans = {str(row["code"]): row for row in store.all_records("subscription_plan")}
    by_status: dict[str, int] = {}
    cohorts: dict[str, int] = {}
    monthly_cents = 0
    for row in subscriptions:
        by_status[str(row["status"])] = by_status.get(str(row["status"]), 0) + 1
        month = str(row["started_on"])[:7]
        cohorts[month] = cohorts.get(month, 0) + 1
        if row["status"] == "active":
            plan = plans.get(str(row["plan"]))
            if plan is not None:
                monthly_cents += (
                    int(plan["price_cents"] or 0) * 30 // max(1, int(plan["interval_days"] or 1))
                )
    total = len(subscriptions)
    cancelled = by_status.get("cancelled", 0)
    active = by_status.get("active", 0)
    return {
        "as_of": today.isoformat(),
        "by_status": by_status,
        "total_subscriptions": total,
        "churn_bp": cancelled * 10_000 // total if total else 0,
        "monthly_revenue_cents": monthly_cents,
        "boxes_sent_total": sum(int(row["boxes_sent"] or 0) for row in subscriptions),
        "average_boxes_per_active_tenths": (
            sum(int(row["boxes_sent"] or 0) for row in subscriptions if row["status"] == "active")
            * 10
            // active
            if active
            else 0
        ),
        "cohorts_by_start_month": dict(sorted(cohorts.items())),
    }
