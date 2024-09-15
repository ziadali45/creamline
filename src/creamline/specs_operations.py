"""Operations declarations: equipment, CIP, maintenance, utilities, shifts."""

from creamline.declarations import bp, choice, count, date_field, integer, mdeg, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("operations", "equipment, cleaning-in-place, maintenance, utilities, shifts")

EQUIPMENT = area.declare(
    "equipment",
    text("name", required=True),
    choice(
        "kind",
        (
            "pasteuriser",
            "vat",
            "press",
            "brine_tank",
            "refrigeration",
            "boiler",
            "compressor",
            "packaging_line",
            "other",
        ),
        required=True,
    ),
    text("location"),
    date_field("installed_on"),
    count("service_interval_days", minimum=0, default=90),
    date_field("last_serviced_on"),
    flow="active>maintenance|retired; maintenance>active|retired",
    summary="One item of plant. Maintenance tasks and CIP cycles "
    "attach to it; completing maintenance stamps last_serviced_on.",
    table="equipment",
)

CIP_CYCLE = area.declare(
    "cip_cycle",
    ref("equipment", "equipment", required=True),
    date_field("cycle_on", required=True),
    bp("caustic_bp", minimum=0, maximum=10000),
    mdeg("temperature_mdeg", minimum=0, maximum=120000),
    count("duration_minutes", minimum=0),
    count("rinse_ph_centi", minimum=0, maximum=1400),
    flow="recorded>verified|void",
    summary="One cleaning-in-place cycle. Verification is a domain "
    "decision: caustic strength, temperature, duration, and final "
    "rinse pH must all sit inside their compliance bands.",
)

MAINTENANCE_TASK = area.declare(
    "maintenance_task",
    ref("equipment", "equipment", required=True),
    choice(
        "task_type",
        ("inspect", "lubricate", "calibrate", "repair", "replace"),
        required=True,
    ),
    date_field("due_on", required=True),
    count("interval_days", minimum=0, default=0),
    date_field("done_on"),
    integer("cost_cents", minimum=0, default=0),
    flow="pending>done|skipped",
    summary="Scheduled maintenance for one item of equipment. "
    "Completing a task with an interval schedules the next "
    "occurrence from the due date.",
)

UTILITY_READING = area.declare(
    "utility_reading",
    choice(
        "utility",
        ("electricity_kwh", "water_litres", "steam_kg", "gas_m3", "refrigerant_kg"),
        required=True,
    ),
    date_field("reading_on", required=True),
    count("quantity", required=True, minimum=0),
    integer("cost_cents", required=True, minimum=0),
    flow="recorded>void",
    summary="One metered utility consumption record with its exact "
    "cost in cents, for cost-per-litre and energy reporting.",
)

SHIFT = area.declare(
    "shift",
    text("staff_name", required=True),
    choice(
        "role",
        ("maker", "qa", "packer", "driver", "cleaner", "manager"),
        required=True,
    ),
    date_field("shift_on", required=True),
    text("starts_at", required=True),
    text("ends_at", required=True),
    flow="scheduled>worked|absent|cancelled",
    summary="One staff shift. Windows are HH:MM on one day; the same "
    "person may not hold overlapping scheduled shifts.",
)

CALIBRATION_RECORD = area.declare(
    "calibration_record",
    ref("equipment", "equipment", required=True),
    date_field("calibrated_on", required=True),
    date_field("due_on", required=True),
    choice("result", ("pass", "adjusted", "fail"), required=True),
    text("certificate_reference"),
    text("provider"),
    flow="recorded>void",
    summary="One instrument calibration: thermometers, scales, "
    "pH meters, flow meters. Due date follows calibration; "
    "reports surface equipment whose latest calibration is "
    "overdue or failed, because measurements from it cannot be "
    "trusted for acceptance decisions.",
)
