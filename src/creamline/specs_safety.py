"""Safety declarations: lab samples/results, HACCP, recall, traceability."""

from creamline.declarations import (
    boolean,
    choice,
    count,
    date_field,
    ref,
    text,
)
from creamline.registry import REGISTRY, entity

area = REGISTRY.area("safety", "food safety, lab testing, HACCP, recall, traceability")

area.add(
    entity(
        "lab_sample",
        summary="A sample taken from intake, a silo, a wheel, a finished "
        "lot, or the environment, tracked through testing to reporting.",
        flow="received>testing|void; testing>reported|void",
        fields=(
            choice("source_type", ("intake", "silo", "wheel", "lot", "environment"), required=True),
            text("source_code", required=True),
            date_field("sampled_on", required=True),
            text("sampler"),
        ),
    )
)

area.add(
    entity(
        "lab_result",
        summary="One analyte result against its upper limit. The passed "
        "flag must match result against limit exactly; verification "
        "needs a second actor.",
        flow="recorded>verified|void",
        fields=(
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
        ),
    )
)

area.add(
    entity(
        "haccp_check",
        summary="A scheduled HACCP checkpoint check. Completion needs a "
        "pass/fail result and check date; a fail needs a corrective "
        "action. Interval checks reschedule from the due date.",
        flow="pending>done|overdue|skipped; overdue>done|skipped",
        fields=(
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
        ),
    )
)

area.add(
    entity(
        "recall_case",
        summary="A recall opened against a finished lot. Opening a case "
        "moves the lot to recalled in the same transaction.",
        flow="open>contained|closed; contained>closed",
        fields=(
            ref("lot", "finished_lot", required=True),
            date_field("opened_on", required=True),
            text("reason", required=True),
            choice("severity", ("low", "medium", "high", "critical"), default="medium"),
        ),
    )
)

area.add(
    entity(
        "trace_link",
        summary="One traceability edge between records: supplier into "
        "intake, intake into silo, batch into wheel, wheel into lot, "
        "lot shipped to customer. Recall scope walks these edges.",
        flow="recorded>void",
        fields=(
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
        ),
    )
)
