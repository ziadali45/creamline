"""Market commands: summary, subscriptions due, send box."""

from __future__ import annotations

from datetime import date

from creamline.commands import (
    ON_ARG,
    Arg,
    Context,
    date_value,
    read_command,
    summary_command,
    write_command,
)
from creamline.declarations import Value
from creamline.domain_market import (
    market_summary,
    send_box,
    subscription_retention,
    subscriptions_due,
)

summary_command(
    "market",
    "stalls, market sales by method and stall, subscriptions due, box revenue",
    market_summary,
    dated=True,
)


@read_command(
    "market",
    "subscriptions-due",
    "active subscriptions with a box due on or before a date",
    args=(ON_ARG,),
)
def due(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    rows = subscriptions_due(ctx.store, on)
    return {"on": on.isoformat(), "subscriptions": rows, "count": len(rows)}


@write_command(
    "market",
    "send-box",
    "pack and send the due subscription box, advancing the cadence",
    args=(
        Arg("subscription", positional=True, required=True, help="subscription code"),
        ON_ARG,
    ),
)
def send(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    box = send_box(ctx.store, str(args["subscription"]), ctx.actor.name, date_value(args))
    subscription = ctx.store.get("subscription", str(args["subscription"]))
    return {
        "box": box["code"],
        "subscription": subscription["code"],
        "units": box["units"],
        "price_cents": box["price_cents"],
        "boxes_sent": subscription["boxes_sent"],
        "next_box_on": subscription["next_box_on"],
    }


@read_command(
    "market",
    "retention",
    "subscription status mix, churn, monthly revenue, cohorts",
)
def retention(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return subscription_retention(ctx.store, date.today())
