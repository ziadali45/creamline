"""Retail domain rules: gift-card balances.

Balance is set from the initial value at sale, decremented only
by redemptions inside the same transaction, and restored by
voiding a redemption. A card is redeemed exactly at zero balance
and expired cards refuse further spends.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import date_of

if TYPE_CHECKING:
    from creamline.store import Store


def _card_validate(store: Store, values: Record, existing: Record | None) -> None:
    sold, expires = date_of(values.get("sold_on")), date_of(values.get("expires_on"))
    if sold and expires and expires < sold:
        raise ValidationError("gift_card_window", f"gift card expires {expires} before sold {sold}")
    if existing is None and int(values.get("balance_cents") or 0) not in (
        0,
        int(values.get("initial_cents") or 0),
    ):
        raise ValidationError(
            "gift_card_balance",
            "a new gift card balance is its initial value; spends go through redemptions",
        )


def _card_after_create(store: Store, record: Record, actor: str) -> None:
    if int(record["balance_cents"] or 0) == 0:
        store.adjust(
            "gift_card",
            str(record["code"]),
            {"balance_cents": int(record["initial_cents"] or 0)},
            actor,
            action="gift_card_sold",
            detail=f"{record['initial_cents']} cents",
        )


def _redemption_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    card = store.find("gift_card", str(values.get("card")))
    if card is None:
        return
    if card["status"] != "active":
        raise conflict(
            "gift_card_not_active",
            f"gift card {card['code']!r} is {card['status']}",
        )
    expires = date_of(card["expires_on"])
    redeemed = date_of(values.get("redeemed_on"))
    if expires and redeemed and redeemed > expires:
        raise conflict(
            "gift_card_expired",
            f"gift card {card['code']!r} expired {expires}",
        )
    if int(values.get("amount_cents") or 0) > int(card["balance_cents"] or 0):
        raise conflict(
            "redemption_exceeds_balance",
            f"redemption {values.get('amount_cents')} cents exceeds balance "
            f"{card['balance_cents']} cents on card {card['code']!r}",
        )


def _redemption_after_create(store: Store, record: Record, actor: str) -> None:
    card = store.get("gift_card", str(record["card"]))
    balance = int(card["balance_cents"] or 0) - int(record["amount_cents"] or 0)
    changes: dict[str, str | int | None] = {"balance_cents": balance}
    if balance == 0:
        changes["status"] = "redeemed"
    store.adjust(
        "gift_card",
        str(record["card"]),
        changes,
        actor,
        action="gift_card_redeemed",
        detail=f"{record['amount_cents']} cents via {record['code']}",
    )


def _redemption_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "void":
        return
    card = store.get("gift_card", str(record["card"]))
    balance = int(card["balance_cents"] or 0) + int(record["amount_cents"] or 0)
    changes: dict[str, str | int | None] = {"balance_cents": balance}
    if card["status"] == "redeemed" and balance > 0:
        changes["status"] = "active"
    store.adjust(
        "gift_card",
        str(record["card"]),
        changes,
        actor,
        action="gift_card_redemption_voided",
        detail=str(record["code"]),
    )


def retail_summary(store: Store, today: date) -> dict[str, object]:
    active = store.all_records("gift_card", filters={"status": "active"})
    expiring = [
        row
        for row in active
        if row["expires_on"]
        and today.isoformat()
        <= str(row["expires_on"])
        <= date.fromordinal(today.toordinal() + 30).isoformat()
    ]
    return merged_summary(
        store,
        {
            "outstanding_balance_cents": sum(int(row["balance_cents"] or 0) for row in active),
            "cards_expiring_30d": len(expiring),
            "expiring_balance_cents": sum(int(row["balance_cents"] or 0) for row in expiring),
        },
        cards="gift_card",
        redemptions="gift_card_redemption",
    )


register("gift_card", Hooks(validate=_card_validate, after_create=_card_after_create))
register(
    "gift_card_redemption",
    Hooks(
        validate=_redemption_validate,
        after_create=_redemption_after_create,
        after_transition=_redemption_after_transition,
    ),
)
