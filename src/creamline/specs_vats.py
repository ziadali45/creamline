"""Vat declarations: cheese vats, batches, make sheets, doses."""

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

area = REGISTRY.area("vats", "cheese vats, make sheets, culture dosing, yield")

CHEESE_VAT = area.declare(
    "cheese_vat",
    text("name", required=True, help="display name of the cheese vat"),
    ml("capacity_ml", required=True, minimum=1, help="capacity ml of this cheese vat"),
    text("location", help="location of this cheese vat"),
    flow="active>maintenance|archived; maintenance>active|archived",
    summary="A cheese-making vat with exact capacity.",
)

VAT_BATCH = area.declare(
    "vat_batch",
    ref("vat", "cheese_vat", required=True, help="cheese vat for this vat batch"),
    text("cheese_style", required=True),
    date_field("started_on", required=True, help="date this vat batch was started"),
    ml("milk_volume_ml", required=True, minimum=1, help="milk volume ml of this vat batch"),
    bp("milk_fat_bp", minimum=0, maximum=10000, default=0),
    bp("milk_protein_bp", minimum=0, maximum=10000, default=0),
    bp("expected_yield_bp", minimum=0, maximum=10000, default=1000),
    grams("actual_cheese_grams", minimum=0, default=0),
    ml("whey_ml", minimum=0, default=0, help="whey ml of this vat batch"),
    ref("source_silo", "silo"),
    flow="planned>filling|abandoned; filling>ripening|abandoned; "
    "ripening>cutting|abandoned; cutting>cooking|abandoned; "
    "cooking>draining|abandoned; draining>completed|abandoned",
    summary="One vat of milk becoming cheese. Expected yield in "
    "basis points of milk volume; actual cheese and whey are "
    "recorded at draining so variance is exact, not estimated.",
)

MAKE_SHEET = area.declare(
    "make_sheet",
    ref("batch", "vat_batch", required=True, help="vat batch for this make sheet"),
    text("maker", required=True),
    text("notes", help="notes of this make sheet"),
    flow="draft>in_progress; in_progress>completed; completed>verified",
    summary="The make record for one batch. Verification is an "
    "approval state: a second actor signs the sheet.",
)

MAKE_STEP = area.declare(
    "make_step",
    ref("sheet", "make_sheet", required=True),
    choice(
        "step_name",
        "fill",
        "culture",
        "rennet",
        "cut",
        "cook",
        "drain",
        "mould",
        "press",
        "brine",
        required=True,
    ),
    count("sequence", required=True, minimum=1, help="sequence of this make step"),
    count("planned_minutes", minimum=0, default=0),
    count("actual_minutes", minimum=0, default=0, help="actual minutes of this make step"),
    mdeg("temperature_mdeg", minimum=-5000, maximum=100000),
    count("ph_milli", minimum=0, maximum=14000),
    flow="pending>done|skipped",
    summary="One ordered step on a make sheet with planned and "
    "actual minutes, temperature, and pH in milli-units. Steps "
    "complete in sequence; skipping is explicit, never silent.",
)

CULTURE_DOSE = area.declare(
    "culture_dose",
    ref("batch", "vat_batch", required=True, help="vat batch for this culture dose"),
    ref("culture", "starter_culture", required=True),
    count("doses", required=True, minimum=1),
    date_field("dosed_on", required=True),
    flow="recorded>void",
    summary="Starter culture dosed into a batch. The culture must "
    "be active and in date, with enough doses left; dosing "
    "decrements the lot in the same transaction.",
)

YIELD_INVESTIGATION = area.declare(
    "yield_investigation",
    ref("batch", "vat_batch", required=True, help="batch whose yield variance is investigated"),
    date_field("opened_on", required=True, help="date the investigation opened"),
    integer("variance_bp", required=True, help="signed actual-vs-expected yield variance"),
    choice(
        "cause",
        "milk_composition",
        "culture",
        "cut_size",
        "cook_profile",
        "drain_loss",
        "press_loss",
        "measurement",
        "unknown",
        required=True,
    ),
    text("owner", required=True, help="maker or QA lead owning the investigation"),
    date_field("closed_on"),
    text("finding", help="root-cause finding recorded at closure"),
    flow="open>investigating|escalated; investigating>closed|escalated; escalated>closed",
    summary="A formal look at one completed batch whose yield missed expectation; the "
    "stated variance must match the batch record and closure needs a finding.",
)

CURD_LOSS_RECORD = area.declare(
    "curd_loss_record",
    ref("batch", "vat_batch", required=True, help="batch the curd was lost from"),
    choice("stage", "cutting", "cooking", "draining", "moulding", "pressing", required=True),
    grams("lost_grams", required=True, minimum=1, help="curd mass lost at this stage"),
    grams("recovered_grams", minimum=0, default=0, help="mass recovered back into the make"),
    date_field("recorded_on", required=True),
    text("notes", help="how the loss happened and where the curd went"),
    flow="logged>confirmed|void; confirmed>void",
    summary="Curd lost at one make stage, net of what was recovered; recovered mass may "
    "never exceed lost mass and abandoned batches take no loss records.",
)

WHEY_QUALITY_SAMPLE = area.declare(
    "whey_quality_sample",
    ref("batch", "vat_batch", required=True, help="batch the whey drained from"),
    date_field("sampled_on", required=True),
    bp("fat_bp", minimum=0, maximum=10000, default=0, help="residual fat left in the whey"),
    bp("protein_bp", minimum=0, maximum=10000, default=0),
    count("ph_milli", minimum=0, maximum=14000, help="whey pH in milli-units"),
    choice("disposition", "reuse", "animal_feed", "dispose", required=True),
    flow="sampled>cleared|held; held>cleared|disposed",
    summary="One whey sample judged for reuse: residual fat above the reuse ceiling or pH "
    "outside the reuse band holds the whey instead of clearing it.",
)

MAKE_DEVIATION = area.declare(
    "make_deviation",
    ref("sheet", "make_sheet", required=True, help="make sheet the deviation occurred on"),
    choice(
        "step_name",
        "fill",
        "culture",
        "rennet",
        "cut",
        "cook",
        "drain",
        "mould",
        "press",
        "brine",
        required=True,
    ),
    integer("planned_value", required=True, help="planned value in the stated unit"),
    integer("actual_value", required=True, help="actual value in the stated unit"),
    text("unit", required=True, help="unit both values are stated in, such as minutes or milli-pH"),
    choice("severity", "minor", "major", "critical", required=True),
    text("action_taken", help="correction applied during the make"),
    flow="raised>accepted|corrected; corrected>verified; accepted>verified",
    summary="A make-sheet step that ran off plan: planned against actual in one stated "
    "unit, severity, and the correction; verification is a second actor.",
)

VAT_TURNAROUND = area.declare(
    "vat_turnaround",
    ref("vat", "cheese_vat", required=True, help="vat turned around between batches"),
    ref("batch", "vat_batch", required=True, help="batch drained before the turnaround"),
    date_field("drained_on", required=True),
    date_field("cleaned_on", required=True, help="date cleaning and inspection finished"),
    date_field("next_fill_on", help="date the vat next filled, when known"),
    count("downtime_minutes", minimum=0, default=0, help="minutes the vat stood unavailable"),
    choice("cleaning", "cip", "manual", "caustic_soak", "acid_wash", required=True),
    flow="logged>reviewed|void; reviewed>void",
    summary="One vat turnaround between batches: drain, clean, next fill, and downtime; "
    "dates must run in order and downtime is reviewed against the fleet.",
)
