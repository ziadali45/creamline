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

EQUIPMENT_INSPECTION = area.declare(
    "equipment_inspection",
    ref("equipment", "equipment", required=True, help="machine inspected"),
    date_field("inspected_on", required=True, help="date the inspection was performed"),
    date_field("next_due_on", required=True, help="date the next inspection falls due"),
    text("checklist", required=True, help="inspection checklist followed"),
    choice("result", "pass", "defects_found", "unsafe", required=True),
    count("defect_count", minimum=0, default=0, help="defects found during inspection"),
    text("notes", help="findings, required unless the result is pass"),
    flow="recorded>verified|void",
    summary="One safety inspection of one machine against a "
    "named checklist. The latest verified inspection per "
    "equipment drives the due report, and an unsafe result "
    "names the machine before the next shift uses it.",
)

TOOL_LOAN = area.declare(
    "tool_loan",
    text("tool_name", required=True, help="tool taken from the workshop"),
    text("borrower", required=True, help="who has the tool"),
    date_field("loaned_on", required=True, help="date the tool went out"),
    date_field("due_on", required=True, help="date the tool is due back"),
    flow="loaned>returned|lost",
    summary="One tool out of the workshop. A named tool is out "
    "once at a time; overdue loans name the borrower, and a "
    "lost tool stays on the register until written off.",
)

PART_RECEIPT = area.declare(
    "part_receipt",
    ref("part", "spare_part", required=True, help="spare part received into stock"),
    count("units", required=True, minimum=1, help="units received"),
    date_field("received_on", required=True, help="date the parts arrived"),
    integer("unit_cost_cents", minimum=0, default=0, help="cost per unit on this delivery"),
    text("supplier_name", help="who supplied the parts"),
    flow="recorded>void",
    summary="Parts arriving into spare-part stock. Recording a "
    "receipt increments stock in the same transaction and "
    "voiding reverses it, mirroring part issues so stock "
    "always equals receipts minus issues plus opening count.",
)
