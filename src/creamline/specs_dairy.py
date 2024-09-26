"""Dairy declarations: cream separation, butter, yoghurt, whey."""

from creamline.declarations import (
    bp,
    choice,
    count,
    date_field,
    grams,
    integer,
    mdeg,
    ml,
    ref,
    text,
)
from creamline.registry import REGISTRY

area = REGISTRY.area("dairy", "cream separation, butter churning, yoghurt, whey")

CREAM_BATCH = area.declare(
    "cream_batch",
    ref("silo", "silo", required=True),
    date_field("separated_on", required=True),
    ml("input_ml", required=True, minimum=1),
    ml("cream_ml", required=True, minimum=0),
    ml("skim_ml", required=True, minimum=0),
    bp("fat_bp", minimum=0, maximum=10000),
    flow="separated>churned|used|discarded",
    summary="Cream separated from one silo draw. Cream plus skim "
    "must reconcile exactly with the input volume.",
)

BUTTER_CHURN = area.declare(
    "butter_churn",
    ref("cream_batch", "cream_batch", required=True),
    date_field("churned_on", required=True),
    grams("butter_grams", required=True, minimum=1),
    ml("buttermilk_ml", minimum=0, default=0),
    bp("salt_bp", minimum=0, maximum=10000, default=0),
    flow="churned>packed|discarded",
    summary="One churn of a cream batch. Butter mass may not exceed "
    "the fat in the cream plus a moisture allowance of one quarter.",
)

YOGHURT_BATCH = area.declare(
    "yoghurt_batch",
    ref("silo", "silo", required=True),
    ref("culture", "starter_culture"),
    date_field("cultured_on", required=True),
    ml("milk_ml", required=True, minimum=1),
    count("incubation_minutes", minimum=0, default=0),
    mdeg("incubation_mdeg", minimum=0, maximum=60000),
    count("final_ph_milli", minimum=0, maximum=14000),
    flow="incubating>set|discarded; set>packed|discarded",
    summary="One yoghurt incubation. Setting requires a final pH "
    "between 4.200 and 4.700; outside that band the batch is "
    "discarded, not packed.",
)

WHEY_BATCH = area.declare(
    "whey_batch",
    ref("batch", "vat_batch", required=True),
    date_field("collected_on", required=True),
    ml("volume_ml", required=True, minimum=1),
    bp("protein_bp", minimum=0, maximum=10000),
    choice(
        "disposition",
        ("animal_feed", "ricotta", "fertiliser", "disposal"),
        required=True,
    ),
    flow="collected>used|disposed",
    summary="Whey drained from one vat batch, tracked to a "
    "disposition so effluent load is accounted, not assumed.",
)

WHEY_CONTRACT = area.declare(
    "whey_contract",
    text("buyer", required=True),
    integer("price_cents_per_1000l", required=True, minimum=0),
    date_field("starts_on", required=True),
    date_field("ends_on", required=True),
    ml("min_monthly_ml", minimum=0, default=0),
    flow="draft>active|terminated; active>terminated",
    summary="A whey offtake contract: buyer, price per thousand "
    "litres, window, and optional monthly minimum. Period "
    "value prices used animal-feed whey under the active "
    "contract covering the period, and flags a shortfall "
    "against the minimum instead of hiding it.",
)
