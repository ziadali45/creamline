"""Retail declarations: gift cards and redemptions."""

from creamline.declarations import date_field, integer, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("retail", "gift cards sold and redeemed in the shop")

GIFT_CARD = area.declare(
    "gift_card",
    integer("initial_cents", required=True, minimum=1),
    integer("balance_cents", minimum=0, default=0),
    date_field("sold_on", required=True, help="date this gift card was sold"),
    date_field("expires_on", help="expires on of this gift card"),
    text("purchaser"),
    flow="active>redeemed|expired|void",
    summary="One gift card. Balance starts at the initial value "
    "when sold, falls only through redemptions, and the card "
    "moves to redeemed exactly when the balance reaches zero. "
    "Expired cards refuse redemption.",
)

GIFT_CARD_REDEMPTION = area.declare(
    "gift_card_redemption",
    ref("card", "gift_card", required=True),
    date_field("redeemed_on", required=True),
    integer("amount_cents", required=True, minimum=1, help="gift card redemption amount cents"),
    text("till_reference"),
    flow="recorded>void",
    summary="One spend against a gift card. Recording decrements "
    "the balance atomically and refuses beyond it; voiding "
    "restores the balance and reactivates a redeemed card.",
)
