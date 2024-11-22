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
    ref("silo", "silo", required=True, help="silo for this cream batch"),
    date_field("separated_on", required=True),
    ml("input_ml", required=True, minimum=1, help="input ml of this cream batch"),
    ml("cream_ml", required=True, minimum=0, help="cream ml of this cream batch"),
    ml("skim_ml", required=True, minimum=0, help="skim ml of this cream batch"),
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
    ref("silo", "silo", required=True, help="silo for this yoghurt batch"),
    ref("culture", "starter_culture"),
    date_field("cultured_on", required=True),
    ml("milk_ml", required=True, minimum=1, help="milk ml of this yoghurt batch"),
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
    ref("batch", "vat_batch", required=True, help="vat batch for this whey batch"),
    date_field("collected_on", required=True, help="date this whey batch was collected"),
    ml("volume_ml", required=True, minimum=1, help="volume ml of this whey batch"),
    bp("protein_bp", minimum=0, maximum=10000),
    choice("disposition", "animal_feed", "ricotta", "fertiliser", "disposal", required=True),
    flow="collected>used|disposed",
    summary="Whey drained from one vat batch, tracked to a "
    "disposition so effluent load is accounted, not assumed.",
)

WHEY_CONTRACT = area.declare(
    "whey_contract",
    text("buyer", required=True),
    integer("price_cents_per_1000l", required=True, minimum=0),
    date_field("starts_on", required=True, help="starts on of this whey contract"),
    date_field("ends_on", required=True, help="ends on of this whey contract"),
    ml("min_monthly_ml", minimum=0, default=0),
    flow="draft>active|terminated; active>terminated",
    summary="A whey offtake contract: buyer, price per thousand "
    "litres, window, and optional monthly minimum. Period "
    "value prices used animal-feed whey under the active "
    "contract covering the period, and flags a shortfall "
    "against the minimum instead of hiding it.",
)

SEPARATOR_RUN = area.declare(
    "separator_run",
    ref("silo", "silo", required=True, help="silo for this separator run"),
    date_field("run_on", required=True, help="run on of this separator run"),
    ml("input_ml", required=True, minimum=1, help="input ml of this separator run"),
    ml("cream_ml", required=True, minimum=0, help="cream ml of this separator run"),
    ml("skim_ml", required=True, minimum=0, help="skim ml of this separator run"),
    ml("sludge_ml", minimum=0, default=0),
    bp("fat_in_bp", required=True, minimum=0, maximum=10000),
    bp("fat_cream_bp", required=True, minimum=0, maximum=10000),
    bp("fat_skim_bp", required=True, minimum=0, maximum=10000),
    flow="recorded>void",
    summary="One separator pass over a silo draw. Cream, skim, and "
    "sludge must reconcile exactly with input, skim may not carry "
    "more fat than the incoming milk, and cream must be richer "
    "than the input — separation concentrates, it does not dilute.",
)

BUTTER_PACKING_RUN = area.declare(
    "butter_packing_run",
    ref("churn", "butter_churn", required=True),
    date_field("packed_on", required=True, help="date this butter packing run was packed"),
    grams("pack_size_grams", required=True, minimum=1),
    count("packs", required=True, minimum=1),
    grams("waste_grams", minimum=0, default=0, help="waste grams of this butter packing run"),
    text("line"),
    flow="recorded>void",
    summary="One packing run over a churn: packs of a stated size "
    "plus trim waste. Cumulative packed plus waste across runs "
    "may not exceed the churn butter mass.",
)

YOGHURT_PACKING_RUN = area.declare(
    "yoghurt_packing_run",
    ref("batch", "yoghurt_batch", required=True),
    date_field("packed_on", required=True, help="date this yoghurt packing run was packed"),
    ml("pot_ml", required=True, minimum=1),
    count("pots", required=True, minimum=1),
    ml("waste_ml", minimum=0, default=0),
    choice("flavour", "plain", "fruit", "honey", "vanilla", required=True, default="plain"),
    flow="recorded>void",
    summary="One pot-filling run over a set yoghurt batch. "
    "Cumulative filled volume plus waste may not exceed the "
    "batch milk volume.",
)

SKIM_DISPOSITION = area.declare(
    "skim_disposition",
    ref("separator_run", "separator_run", required=True),
    choice(
        "disposition",
        "cottage_cheese",
        "casein",
        "powder",
        "animal_feed",
        "disposal",
        required=True,
    ),
    ml("volume_ml", required=True, minimum=1, help="volume ml of this skim disposition"),
    date_field("dispatched_on", required=True),
    text("destination"),
    flow="recorded>void",
    summary="Skim milk from one separator run sent to a stated "
    "disposition. Cumulative dispositions may not exceed the "
    "skim volume the run produced, so skim is accounted like "
    "whey rather than disappearing down the drain unrecorded.",
)
