"""Safety declarations: lab samples/results, HACCP, recall, traceability."""

from creamline.declarations import (
    boolean,
    choice,
    count,
    date_field,
    ref,
    text,
)
from creamline.registry import REGISTRY

area = REGISTRY.area("safety", "food safety, lab testing, HACCP, recall, traceability")

LAB_SAMPLE = area.declare(
    "lab_sample",
    choice("source_type", "intake", "silo", "wheel", "lot", "environment", required=True),
    text("source_code", required=True, help="source code of this lab sample"),
    date_field("sampled_on", required=True, help="sampled on of this lab sample"),
    text("sampler"),
    flow="received>testing|void; testing>reported|void",
    summary="A sample taken from intake, a silo, a wheel, a finished "
    "lot, or the environment, tracked through testing to reporting.",
)

LAB_RESULT = area.declare(
    "lab_result",
    ref("sample", "lab_sample", required=True),
    choice(
        "analyte",
        "listeria",
        "salmonella",
        "ecoli",
        "somatic_cell",
        "bacterial",
        "antibiotic",
        "moisture",
        "fat",
        required=True,
    ),
    count("result_value", required=True, minimum=0),
    count("limit_value", required=True, minimum=0),
    text("unit", help="unit of this lab result"),
    boolean("passed", default=0, help="passed of this lab result"),
    flow="recorded>verified|void",
    summary="One analyte result against its upper limit. The passed "
    "flag must match result against limit exactly; verification "
    "needs a second actor.",
)

HACCP_CHECK = area.declare(
    "haccp_check",
    text("checkpoint", required=True),
    choice(
        "area", "intake", "pasteurisation", "vat", "aging", "packaging", "cold_store", required=True
    ),
    date_field("due_on", required=True, help="date this haccp check was due"),
    count("interval_days", minimum=0, default=0, help="interval days of this haccp check"),
    choice("result", "pending", "pass", "fail", default="pending"),
    date_field("checked_on"),
    text("corrective_action", help="corrective action of this haccp check"),
    flow="pending>done|overdue|skipped; overdue>done|skipped",
    summary="A scheduled HACCP checkpoint check. Completion needs a "
    "pass/fail result and check date; a fail needs a corrective "
    "action. Interval checks reschedule from the due date.",
)

RECALL_CASE = area.declare(
    "recall_case",
    ref("lot", "finished_lot", required=True, help="finished lot for this recall case"),
    date_field("opened_on", required=True, help="date this recall case was opened"),
    text("reason", required=True, help="reason of this recall case"),
    choice("severity", "low", "medium", "high", "critical", default="medium"),
    flow="open>contained|closed; contained>closed",
    summary="A recall opened against a finished lot. Opening a case "
    "moves the lot to recalled in the same transaction.",
)

TRACE_LINK = area.declare(
    "trace_link",
    text("from_type", required=True),
    text("from_code", required=True),
    text("to_type", required=True),
    text("to_code", required=True),
    choice(
        "relation",
        "supplied_into",
        "stored_in",
        "made_into",
        "packed_from",
        "shipped_to",
        required=True,
    ),
    date_field("linked_on", required=True),
    flow="recorded>void",
    summary="One traceability edge between records: supplier into "
    "intake, intake into silo, batch into wheel, wheel into lot, "
    "lot shipped to customer. Recall scope walks these edges.",
)

ATP_SWAB = area.declare(
    "atp_swab",
    ref("equipment", "equipment", required=True, help="equipment for this atp swab"),
    date_field("swabbed_on", required=True),
    text("surface", required=True),
    count("rlu", required=True, minimum=0),
    count("limit_rlu", minimum=1, default=150),
    boolean("passed", default=0, help="passed of this atp swab"),
    text("corrective_action", help="corrective action of this atp swab"),
    flow="recorded>void",
    summary="One ATP hygiene swab after cleaning. Passed must "
    "match the reading against its limit exactly; a failing "
    "swab requires a corrective action, normally a re-clean "
    "and re-swab, recorded on the swab itself.",
)

CORRECTIVE_ACTION = area.declare(
    "corrective_action",
    choice(
        "source_type",
        "haccp_check",
        "lab_result",
        "atp_swab",
        "inspection",
        "complaint",
        "audit",
        required=True,
    ),
    text("source_code", required=True, help="source code of this corrective action"),
    text("description", required=True, help="description of this corrective action"),
    text("owner", required=True),
    choice("severity", "minor", "major", "critical", required=True, default="major"),
    date_field("opened_on", required=True, help="date this corrective action was opened"),
    date_field("due_on", required=True, help="date this corrective action was due"),
    date_field("completed_on", help="date this corrective action was completed"),
    text("verified_by", help="verified by of this corrective action"),
    flow="open>in_progress|completed; in_progress>completed; "
    "completed>verified|reopened; verified>reopened; "
    "reopened>in_progress|completed",
    summary="A corrective action raised from a failed check, lab "
    "result, swab, inspection, complaint, or audit. Completion "
    "stamps the date; verification needs an actor other than the "
    "owner and the creator, so nobody closes their own action.",
)

RECALL_DRILL = area.declare(
    "recall_drill",
    text("scenario", required=True),
    date_field("started_on", required=True, help="date this recall drill was started"),
    count("target_minutes", required=True, minimum=1),
    count("actual_minutes", minimum=0, default=0, help="actual minutes of this recall drill"),
    count("lots_in_scope", required=True, minimum=1),
    count("lots_traced", minimum=0, default=0),
    count("customers_total", minimum=0, default=0),
    count("customers_contacted", minimum=0, default=0),
    text("lessons"),
    flow="planned>running|cancelled; running>completed|cancelled",
    summary="A mock recall exercised against the clock. Completion "
    "requires an actual duration and counts that cannot exceed "
    "their scope; a drill passes only when every lot is traced, "
    "every customer contacted, and the target time is met.",
)

ALLERGEN_CHANGEOVER = area.declare(
    "allergen_changeover",
    ref("equipment", "equipment", required=True, help="equipment for this allergen changeover"),
    text("from_product", required=True),
    text("to_product", required=True),
    choice("allergen", "milk", "egg", "soy", "nut", "gluten", "sesame", required=True),
    date_field("cleaned_on", required=True),
    choice("method", "wet_clean", "dry_clean", "flush", "full_cip", required=True),
    text("verified_by", help="verified by of this allergen changeover"),
    flow="recorded>verified|void",
    summary="An allergen changeover clean between two products on "
    "one equipment item. The products must differ, and "
    "verification needs a second actor: the person who cleaned "
    "does not sign off their own changeover.",
)

PEST_CONTROL_VISIT = area.declare(
    "pest_control_visit",
    text("area", required=True),
    date_field("visited_on", required=True),
    text("provider", help="provider of this pest control visit"),
    count("bait_stations_total", required=True, minimum=1),
    count("bait_stations_checked", required=True, minimum=0),
    count("findings", minimum=0, default=0),
    date_field("next_due_on", required=True),
    text("notes", help="notes of this pest control visit"),
    flow="recorded>void",
    summary="One pest-control contractor visit to an area. Checked "
    "stations may not exceed the stations installed, and the "
    "next visit must be scheduled after this one.",
)
