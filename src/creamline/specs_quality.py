"""Quality declarations: competitions and sensory panels."""

from creamline.declarations import choice, count, date_field, ref, text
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
