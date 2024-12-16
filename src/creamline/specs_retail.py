"""Retail declarations: gift cards and redemptions."""

from creamline.declarations import choice, count, date_field, integer, ref, text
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

LOYALTY_MEMBER = area.declare(
    "loyalty_member",
    text("name", required=True, help="display name of the loyalty member"),
    text("email", help="contact email for statements and offers"),
    date_field("joined_on", required=True, help="date the member joined"),
    count("points_balance", minimum=0, default=0, help="points currently held"),
    choice("tier", "bronze", "silver", "gold", default="bronze"),
    flow="active>suspended|closed; suspended>active|closed",
    summary="One shop loyalty member. Points move only through "
    "loyalty transactions, and tier follows the balance: silver "
    "from 500 points, gold from 1000, recomputed on every move.",
)

LOYALTY_TRANSACTION = area.declare(
    "loyalty_transaction",
    ref("member", "loyalty_member", required=True, help="member earning or spending"),
    date_field("transacted_on", required=True, help="date of the points movement"),
    choice("kind", "earn", "redeem", "adjust", "expire", required=True),
    integer("points", required=True, help="signed points movement"),
    integer("spend_cents", minimum=0, default=0, help="till spend behind an earn"),
    text("note", help="why an adjustment was made"),
    flow="recorded>void",
    summary="One points movement. Earns are one point per whole "
    "100 cents spent, redemptions and expiries cannot exceed the "
    "balance, and voiding reverses the movement exactly.",
)

SHOP_PROMOTION = area.declare(
    "shop_promotion",
    text("name", required=True, help="display name of the promotion"),
    text("product_name", help="product discounted; blank means whole shop"),
    date_field("starts_on", required=True, help="first day of the promotion"),
    date_field("ends_on", required=True, help="last day of the promotion"),
    count("discount_bp", required=True, minimum=1, maximum=5000, help="discount in basis points"),
    integer("minimum_spend_cents", minimum=0, default=0, help="basket threshold to qualify"),
    flow="draft>active|ended; active>ended",
    summary="One shop promotion window. Discounts cap at half "
    "price, and two active promotions for the same product may "
    "not overlap, so the till never stacks ambiguous offers.",
)

TILL_RECONCILIATION = area.declare(
    "till_reconciliation",
    text("till", required=True, help="which till was counted"),
    date_field("business_on", required=True, help="trading day reconciled"),
    integer("expected_cents", required=True, minimum=0, help="takings the system expects"),
    integer("cash_cents", required=True, minimum=0, help="cash counted in the drawer"),
    integer("card_cents", required=True, minimum=0, help="card takings settled"),
    text("notes", help="explanation when the variance is large"),
    flow="recorded>approved|void",
    summary="One till count against expected takings. Variance "
    "beyond 500 cents either way requires a written explanation, "
    "and approval is segregated from the person who counted.",
)
