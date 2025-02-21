"""Quality declarations: competitions and sensory panels."""

from creamline.declarations import (
    SEVERITIES,
    boolean,
    choice,
    count,
    date_field,
    grams,
    mdeg,
    ref,
    text,
)
from creamline.registry import REGISTRY

area = REGISTRY.area("quality", "competition entries, sensory panels and scores")

COMPETITION_ENTRY = area.declare(
    "competition_entry",
    ref("wheel", "cheese_wheel", required=True, help="cheese wheel for this competition entry"),
    text("competition", required=True),
    text("category", required=True),
    date_field("entered_on", required=True),
    choice("medal", "none", "bronze", "silver", "gold", default="none"),
    flow="entered>judged|withdrawn",
    summary="One wheel entered in one competition category. A "
    "wheel holds one live entry per competition, and judging "
    "records the medal awarded, none included.",
)

SENSORY_PANEL = area.declare(
    "sensory_panel",
    date_field("held_on", required=True),
    text("product_name", required=True, help="product name of this sensory panel"),
    count("panellists", required=True, minimum=1, maximum=30),
    flow="scheduled>held|cancelled",
    summary="One sensory evaluation session for a product. "
    "Scores attach per panellist and attribute; averages are "
    "reported for held panels only.",
)

SENSORY_SCORE = area.declare(
    "sensory_score",
    ref("panel", "sensory_panel", required=True),
    text("panellist", required=True),
    choice("attribute", "appearance", "aroma", "flavour", "texture", "overall", required=True),
    count("score", required=True, minimum=0, maximum=100, help="score of this sensory score"),
    flow="recorded>void",
    summary="One panellist's score for one attribute, 0 to 100. "
    "A panellist scores each attribute once per panel.",
)

CUSTOMER_COMPLAINT = area.declare(
    "customer_complaint",
    text("complainant", required=True, help="who raised the complaint"),
    date_field("received_on", required=True, help="date the complaint arrived"),
    text("product_name", required=True, help="product complained about"),
    text("lot_reference", help="lot code from the pack, when known"),
    choice(
        "category",
        "quality",
        "foreign_body",
        "packaging",
        "labelling",
        "service",
        required=True,
    ),
    choice("severity", *SEVERITIES, required=True),
    text("description", required=True, help="what the customer reported"),
    date_field("resolved_on", help="stamped when the complaint resolves"),
    flow="open>investigating|rejected; investigating>resolved|rejected",
    summary="One customer complaint through investigation. "
    "Critical complaints must name the lot so traceability starts "
    "immediately, and resolution stamps its date for ageing.",
)

RETAINED_SAMPLE = area.declare(
    "retained_sample",
    ref("finished_lot", "finished_lot", required=True, help="lot the sample was kept from"),
    date_field("sampled_on", required=True, help="date the sample was taken"),
    grams("quantity_grams", required=True, minimum=1, help="weight of sample retained"),
    text("storage_location", required=True, help="where the sample is kept"),
    date_field("retain_until", required=True, help="date the sample may be disposed"),
    flow="stored>tested|disposed; tested>disposed",
    summary="One retained sample from a finished lot, kept past "
    "shelf life for complaint investigation. Quantity may not "
    "exceed the lot, and overdue disposal is reported.",
)

SHELF_LIFE_TEST = area.declare(
    "shelf_life_test",
    text("product_name", required=True, help="product under test"),
    date_field("started_on", required=True, help="date the test packs were sealed"),
    count("target_days", required=True, minimum=1, help="shelf life being proven, in days"),
    mdeg("storage_mdeg", help="storage temperature in milli-degrees"),
    count("packs_tested", minimum=1, default=1, help="packs in the test"),
    text("notes", help="observations during the test"),
    flow="running>passed|failed",
    summary="One shelf-life trial. Passing requires the full "
    "target duration to have elapsed since sealing; failing can "
    "happen any day the product does.",
)

COMPOSITION_RESULT = area.declare(
    "composition_result",
    text("sample_reference", required=True, help="sample the result belongs to"),
    choice(
        "test_type",
        "moisture",
        "fat",
        "salt",
        "ph",
        "protein",
        "calcium",
        required=True,
    ),
    date_field("sampled_on", required=True, help="date the sample was taken"),
    count("result_milli", required=True, minimum=0, help="measured result in milli-units"),
    count("limit_milli", required=True, minimum=0, help="specification limit in milli-units"),
    boolean("within_spec", required=True, help="whether the result meets specification"),
    text("lab_name", help="laboratory that ran the test"),
    flow="recorded>void",
    summary="One composition result against its specification "
    "limit. The within-spec flag must agree with result versus "
    "limit, so a failing result cannot be filed as a pass.",
)
