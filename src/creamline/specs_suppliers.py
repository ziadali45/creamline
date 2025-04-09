"""Supplier declarations: farms, supply contracts, delivery slots."""

from creamline.declarations import (
    bp,
    choice,
    count,
    date_field,
    integer,
    ml,
    ref,
    text,
)
from creamline.registry import REGISTRY
from creamline.units import WEEKDAYS

area = REGISTRY.area("suppliers", "milk suppliers, contracts, delivery slots")

SUPPLIER = area.declare(
    "supplier",
    text("name", required=True, help="display name of the supplier"),
    text("region"),
    text("contact_email", help="contact email of this supplier"),
    count("herd_size", minimum=0),
    count("distance_km", minimum=0),
    count("payment_terms_days", minimum=0, maximum=365, default=30),
    text("certification"),
    flow="prospect>active|archived; active>suspended|archived; suspended>active|archived",
    summary="A farm or collection point supplying raw milk. Only "
    "active suppliers may deliver into intake.",
)

CONTRACT = area.declare(
    "contract",
    ref("supplier", "supplier", required=True, help="supplier for this contract"),
    date_field("starts_on", required=True, help="starts on of this contract"),
    date_field("ends_on", required=True, help="ends on of this contract"),
    # *_cents fields are integer-kind: the CLI takes exact cents.
    integer("base_price_cents_per_litre", required=True, minimum=1),
    bp("base_fat_bp", minimum=0, maximum=10000, default=370),
    bp("base_protein_bp", minimum=0, maximum=10000, default=320),
    bp("fat_premium_bp", minimum=0, maximum=10000, default=0),
    bp("protein_premium_bp", minimum=0, maximum=10000, default=0),
    ml("min_volume_ml", minimum=0, default=0),
    ml("max_volume_ml", minimum=0, default=0),
    flow="draft>approved|terminated; approved>active|terminated; active>expired|terminated",
    summary="A milk supply contract: base price per litre with fat "
    "and protein premiums in basis points over the base composition, "
    "and a committed volume window. Approval needs a second actor.",
)

DELIVERY_SLOT = area.declare(
    "delivery_slot",
    ref("supplier", "supplier", required=True, help="supplier for this delivery slot"),
    choice("weekday", *WEEKDAYS, required=True),
    text("window_start", required=True),
    text("window_end", required=True),
    ml("capacity_ml", minimum=0, default=0),
    flow="active>paused|archived; paused>active|archived",
    summary="A recurring weekly tanker window for one supplier. "
    "Windows for the same supplier and weekday must not overlap.",
)

MILK_PAYMENT_RUN = area.declare(
    "milk_payment_run",
    text("period", required=True, help="YYYY-MM period this run pays for"),
    date_field("run_on", required=True, help="date the run was built"),
    integer("total_cents", minimum=0, default=0, help="sum of line net amounts"),
    count("supplier_count", minimum=0, default=0),
    count("load_count", minimum=0, default=0),
    flow="draft>approved|void; approved>paid|void",
    summary="One monthly milk payment run. Building a run prices every "
    "accepted load in the period under its covering contract, applies "
    "assessed quality deductions, and writes one line per supplier; "
    "approval is a second actor and paid is final.",
)

SUPPLIER_PAYMENT_LINE = area.declare(
    "supplier_payment_line",
    ref("run", "milk_payment_run", required=True, help="payment run this line belongs to"),
    ref("supplier", "supplier", required=True, help="supplier this line pays"),
    count("loads", minimum=0, default=0),
    ml("volume_ml", minimum=0, default=0),
    bp("weighted_fat_bp", minimum=0, maximum=10000, default=0),
    bp("weighted_protein_bp", minimum=0, maximum=10000, default=0),
    integer("gross_cents", minimum=0, default=0),
    integer("deductions_cents", minimum=0, default=0),
    integer("bonus_cents", minimum=0, default=0),
    integer("net_cents", minimum=0, default=0, help="gross plus bonus minus deductions"),
    flow="recorded>void",
    summary="One supplier's line in a payment run: volume, composition, "
    "gross value at contract prices, deductions, volume bonus, and the "
    "net that must reconcile exactly or the line is refused.",
)

QUALITY_DEDUCTION = area.declare(
    "quality_deduction",
    ref("supplier", "supplier", required=True, help="supplier the deduction charges"),
    text("period", required=True, help="YYYY-MM period the deduction belongs to"),
    choice(
        "reason",
        "somatic_cell",
        "bacterial",
        "temperature",
        "antibiotic",
        "late_delivery",
        "water_added",
        required=True,
    ),
    integer("amount_cents", required=True, minimum=1),
    count("loads_affected", minimum=0, default=0),
    text("evidence", help="test or notice codes behind the deduction"),
    flow="assessed>applied|waived",
    summary="A quality charge against one supplier for one period. "
    "Assessed deductions are picked up by the next payment run for "
    "that period and marked applied; waiving needs a stated reason "
    "in the audit trail, never a silent delete.",
)

VOLUME_BONUS = area.declare(
    "volume_bonus",
    ref("supplier", "supplier", required=True, help="supplier earning the bonus"),
    text("period", required=True, help="YYYY-MM period the bonus belongs to"),
    ml("threshold_ml", required=True, minimum=1),
    ml("delivered_ml", minimum=0, default=0),
    integer("rate_cents_per_litre", minimum=0, default=0),
    integer("earned_cents", minimum=0, default=0),
    flow="earned>paid|forfeited",
    summary="A volume bonus earned when a supplier's accepted volume "
    "in a period crosses the threshold; earned is priced on the whole "
    "delivered volume at the stated per-litre rate.",
)

PAYMENT_ADVICE = area.declare(
    "payment_advice",
    ref("line", "supplier_payment_line", required=True, help="payment line advised"),
    date_field("issued_on", required=True),
    choice("method", "bank_transfer", "cheque", "offset", required=True),
    text("reference", required=True, help="bank or cheque reference"),
    date_field("acknowledged_on"),
    text("dispute_reason"),
    flow="issued>acknowledged|disputed; disputed>resolved",
    summary="The remittance advice sent for one payment line. A dispute "
    "keeps the line visible until resolved; acknowledgement dates are "
    "checked against issue so back-dated receipts refuse.",
)

PRICE_SCHEDULE = area.declare(
    "price_schedule",
    ref("supplier", "supplier", required=True, help="supplier this schedule prices"),
    date_field("effective_from", required=True, help="first day this schedule prices"),
    date_field("effective_to", required=True, help="last day this schedule prices"),
    integer("base_price_cents_per_litre", required=True, minimum=1),
    bp("fat_premium_bp", minimum=0, maximum=10000, default=0),
    bp("protein_premium_bp", minimum=0, maximum=10000, default=0),
    integer(
        "seasonal_adjustment_bp",
        minimum=-5000,
        maximum=5000,
        default=0,
        help="signed seasonal uplift or discount on the base price",
    ),
    flow="draft>approved|void; approved>superseded|void",
    summary="A dated milk price schedule for one supplier. Drafts may "
    "be prepared alongside the approved schedule, but approval (and any "
    "edit while approved) refuses a window overlapping another approved "
    "schedule for the same supplier: supersede the old schedule first, "
    "so exactly one approved price ever covers a day.",
)

TRANSPORT_LEVY = area.declare(
    "transport_levy",
    ref("supplier", "supplier", required=True, help="supplier charged for haulage"),
    text("period", required=True, help="YYYY-MM period the levy belongs to"),
    count("distance_km", minimum=0, default=0, help="one-way collection distance"),
    count("loads", minimum=0, default=0, help="loads hauled in the period"),
    integer("rate_cents_per_load_km", minimum=0, default=0),
    integer("amount_cents", minimum=0, default=0, help="loads x distance x rate, exact"),
    flow="assessed>applied|waived",
    summary="A haulage charge for one supplier and period. The amount "
    "must equal loads times distance times the per-load-kilometre rate "
    "exactly or the levy is refused; applied levies are deducted on "
    "the supplier statement, waived ones stay visible with their amount.",
)

PAYMENT_FORECAST = area.declare(
    "payment_forecast",
    ref("supplier", "supplier", required=True, help="supplier whose payment is forecast"),
    text("period", required=True, help="YYYY-MM period being forecast"),
    ml("forecast_volume_ml", minimum=0, default=0),
    bp("forecast_fat_bp", minimum=0, maximum=10000, default=0),
    bp("forecast_protein_bp", minimum=0, maximum=10000, default=0),
    integer("price_cents_per_litre", required=True, minimum=1),
    integer("forecast_cents", minimum=0, default=0, help="volume priced per litre, exact"),
    choice("basis", "trailing_3m", "contract", "declared", default="trailing_3m"),
    flow="recorded>void",
    summary="A forecast of one supplier's payment for a period on a "
    "stated basis. Forecast cents must price the forecast volume at "
    "the stated per-litre price exactly (half-up), and one live "
    "forecast stands per supplier, period, and basis.",
)

SUPPLIER_STATEMENT = area.declare(
    "supplier_statement",
    ref("supplier", "supplier", required=True, help="supplier the statement is issued to"),
    text("period", required=True, help="YYYY-MM period the statement covers"),
    integer("opening_cents", default=0, help="balance carried into the period, signed"),
    integer("gross_cents", minimum=0, default=0),
    integer("deductions_cents", minimum=0, default=0),
    integer("bonuses_cents", minimum=0, default=0),
    integer("levies_cents", minimum=0, default=0),
    integer("paid_cents", minimum=0, default=0),
    integer("closing_cents", default=0, help="balance carried out, signed"),
    flow="draft>issued|void; issued>acknowledged|disputed; disputed>resolved",
    summary="The monthly statement sent to one supplier. Closing must "
    "equal opening plus gross minus deductions plus bonuses minus "
    "levies minus paid exactly, and one live statement stands per "
    "supplier and period; a dispute keeps it live until resolved.",
)

CONTRACT_RENEWAL = area.declare(
    "contract_renewal",
    ref("contract", "contract", required=True, help="contract being renewed"),
    ref("supplier", "supplier", required=True, help="supplier on that contract"),
    date_field("proposed_starts_on", required=True, help="first day of the renewed term"),
    date_field("proposed_ends_on", required=True, help="last day of the renewed term"),
    integer(
        "price_change_bp",
        minimum=-10000,
        maximum=10000,
        default=0,
        help="signed price movement proposed against the current base",
    ),
    flow="proposed>accepted|declined|expired",
    summary="A proposed renewal of a supply contract. The renewed term "
    "must start after the current contract ends, name the contract's "
    "own supplier, and be the only live proposal for that contract, "
    "so acceptance never races a second offer.",
)
