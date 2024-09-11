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
    choice("source_type", ("intake", "silo", "wheel", "lot", "environment"), required=True),
    text("source_code", required=True),
    date_field("sampled_on", required=True),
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
        (
            "listeria",
            "salmonella",
            "ecoli",
            "somatic_cell",
            "bacterial",
            "antibiotic",
            "moisture",
            "fat",
        ),
        required=True,
    ),
    count("result_value", required=True, minimum=0),
    count("limit_value", required=True, minimum=0),
    text("unit"),
    boolean("passed", default=0),
    flow="recorded>verified|void",
    summary="One analyte result against its upper limit. The passed "
    "flag must match result against limit exactly; verification "
    "needs a second actor.",
)

HACCP_CHECK = area.declare(
    "haccp_check",
    text("checkpoint", required=True),
    choice(
        "area",
        ("intake", "pasteurisation", "vat", "aging", "packaging", "cold_store"),
        required=True,
    ),
    date_field("due_on", required=True),
    count("interval_days", minimum=0, default=0),
    choice("result", ("pending", "pass", "fail"), default="pending"),
    date_field("checked_on"),
    text("corrective_action"),
    flow="pending>done|overdue|skipped; overdue>done|skipped",
    summary="A scheduled HACCP checkpoint check. Completion needs a "
    "pass/fail result and check date; a fail needs a corrective "
    "action. Interval checks reschedule from the due date.",
)

RECALL_CASE = area.declare(
    "recall_case",
    ref("lot", "finished_lot", required=True),
    date_field("opened_on", required=True),
    text("reason", required=True),
    choice("severity", ("low", "medium", "high", "critical"), default="medium"),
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
        ("supplied_into", "stored_in", "made_into", "packed_from", "shipped_to"),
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
    ref("equipment", "equipment", required=True),
    date_field("swabbed_on", required=True),
    text("surface", required=True),
    count("rlu", required=True, minimum=0),
    count("limit_rlu", minimum=1, default=150),
    boolean("passed", default=0),
    text("corrective_action"),
    flow="recorded>void",
    summary="One ATP hygiene swab after cleaning. Passed must "
    "match the reading against its limit exactly; a failing "
    "swab requires a corrective action, normally a re-clean "
    "and re-swab, recorded on the swab itself.",
)
