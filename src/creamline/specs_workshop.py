"""Workshop declarations: spare parts, work orders, part issues."""

from creamline.declarations import choice, count, date_field, integer, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("workshop", "spare parts stock and corrective work orders")

SPARE_PART = area.declare(
    "spare_part",
    text("name", required=True, help="display name of the spare part"),
    ref("equipment", "equipment"),
    count("stock_count", minimum=0, default=0),
    count("reorder_level", minimum=0, default=0),
    integer("unit_cost_cents", minimum=0, default=0),
    flow="active>obsolete",
    summary="One stocked spare part. Stock moves only through "
    "part issues and receipts recorded as issues with negative "
    "units refused; summaries flag parts at or below reorder.",
)

WORK_ORDER = area.declare(
    "work_order",
    ref("equipment", "equipment", required=True, help="equipment for this work order"),
    text("title", required=True),
    choice("priority", "low", "normal", "high", "urgent", default="normal"),
    date_field("opened_on", required=True, help="date this work order was opened"),
    date_field("due_on", help="date this work order was due"),
    date_field("completed_on", help="date this work order was completed"),
    flow="open>in_progress|done|cancelled; in_progress>done|cancelled",
    summary="One corrective job on one machine, distinct from "
    "preventive maintenance tasks. Completing stamps the "
    "equipment service date like maintenance does.",
)

PART_ISSUE = area.declare(
    "part_issue",
    ref("work_order", "work_order", required=True),
    ref("part", "spare_part", required=True),
    count("units", required=True, minimum=1, help="units covered by this part issue"),
    date_field("issued_on", required=True, help="date this part issue was issued"),
    flow="issued>returned",
    summary="Parts taken from stock for one work order. Issuing "
    "decrements stock atomically and refuses beyond stock on "
    "hand; returning restores it.",
)
