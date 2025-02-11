"""Market commands: summary, subscriptions due, send box."""

from __future__ import annotations

from creamline.commands import (
    ON_ARG,
    Context,
    code_arg,
    date_value,
    read_command,
    write_command,
)
from creamline.commands_rows import area_commands
from creamline.domain_fulfilment_reports import (
    assignment_board,
    box_content_report,
    churn_report,
    preference_register,
    wave_report,
)
from creamline.declarations import Value
from creamline.domain_market import (
    market_summary,
    send_box,
    subscription_retention,
    subscriptions_due,
)
from creamline.domain_market_reports import (
    credit_ledger,
    gift_liability,
    pause_calendar,
    substitution_report,
)

market = area_commands("market")


market.summary(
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
        code_arg("subscription"),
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


market.dated(
    "retention", "subscription status mix, churn, monthly revenue, cohorts", subscription_retention
)


market.on("pause-calendar", "pauses holding boxes and starting soon", pause_calendar)
market.on("credit-ledger", "outstanding subscriber credit and expiry", credit_ledger)
market.period("substitutions", "box swaps by reason for a period", substitution_report)
market.on("gift-liability", "unclaimed gift boxes at plan price", gift_liability)


market.period("wave-report", "fulfilment waves and assignment states", wave_report)

market.code(
    "box-contents", "content lines of one box against its unit count", "box", box_content_report
)

market.dated("preferences", "active member packing preferences", preference_register)

market.period("churn-report", "churn reasons, scores, and return intent", churn_report)

market.code(
    "assignment-board", "one wave's assignments in packing sequence", "wave", assignment_board
)
