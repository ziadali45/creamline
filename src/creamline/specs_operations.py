"""Operations declarations: equipment, CIP, maintenance, utilities, shifts."""

from creamline.declarations import bp, choice, count, date_field, integer, mdeg, ml, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("operations", "equipment, cleaning-in-place, maintenance, utilities, shifts")

UTILITIES = ("electricity_kwh", "water_litres", "steam_kg", "gas_m3", "refrigerant_kg")

EQUIPMENT = area.declare(
    "equipment",
    text("name", required=True, help="display name of the equipment"),
    choice(
        "kind",
        "pasteuriser",
        "vat",
        "press",
        "brine_tank",
        "refrigeration",
        "boiler",
        "compressor",
        "packaging_line",
        "other",
        required=True,
    ),
    text("location", help="location of this equipment"),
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
    ref("equipment", "equipment", required=True, help="equipment for this cip cycle"),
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
    ref("equipment", "equipment", required=True, help="equipment for this maintenance task"),
    choice("task_type", "inspect", "lubricate", "calibrate", "repair", "replace", required=True),
    date_field("due_on", required=True, help="date this maintenance task was due"),
    count("interval_days", minimum=0, default=0, help="interval days of this maintenance task"),
    date_field("done_on", help="done on of this maintenance task"),
    integer("cost_cents", minimum=0, default=0, help="cost cents of this maintenance task"),
    flow="pending>done|skipped",
    summary="Scheduled maintenance for one item of equipment. "
    "Completing a task with an interval schedules the next "
    "occurrence from the due date.",
)

UTILITY_READING = area.declare(
    "utility_reading",
    choice("utility", *UTILITIES, required=True),
    date_field("reading_on", required=True),
    count("quantity", required=True, minimum=0),
    integer("cost_cents", required=True, minimum=0, help="cost cents of this utility reading"),
    flow="recorded>void",
    summary="One metered utility consumption record with its exact "
    "cost in cents, for cost-per-litre and energy reporting.",
)

SHIFT = area.declare(
    "shift",
    text("staff_name", required=True),
    choice("role", "maker", "qa", "packer", "driver", "cleaner", "manager", required=True),
    date_field("shift_on", required=True),
    text("starts_at", required=True, help="starts at of this shift"),
    text("ends_at", required=True),
    flow="scheduled>worked|absent|cancelled",
    summary="One staff shift. Windows are HH:MM on one day; the same "
    "person may not hold overlapping scheduled shifts.",
)

CALIBRATION_RECORD = area.declare(
    "calibration_record",
    ref("equipment", "equipment", required=True, help="equipment for this calibration record"),
    date_field("calibrated_on", required=True),
    date_field("due_on", required=True, help="date this calibration record was due"),
    choice("result", "pass", "adjusted", "fail", required=True),
    text("certificate_reference"),
    text("provider", help="provider of this calibration record"),
    flow="recorded>void",
    summary="One instrument calibration: thermometers, scales, "
    "pH meters, flow meters. Due date follows calibration; "
    "reports surface equipment whose latest calibration is "
    "overdue or failed, because measurements from it cannot be "
    "trusted for acceptance decisions.",
)


ENERGY_CONTRACT = area.declare(
    "energy_contract",
    text("supplier_name", required=True),
    text("meter_reference", required=True),
    choice("utility", *UTILITIES, required=True),
    integer("unit_price_milli_cents", required=True, minimum=0),
    integer("standing_charge_cents_per_day", minimum=0, default=0),
    bp("renewable_bp", minimum=0, maximum=10000, default=0),
    date_field("starts_on", required=True, help="starts on of this energy contract"),
    date_field("ends_on", required=True, help="ends on of this energy contract"),
    flow="draft>active|terminated; active>expired|terminated; expired>terminated",
    summary="One utility supply contract for one meter: unit price "
    "in milli-cents per utility unit (24500 is 24.5 cents per "
    "kWh), a daily standing charge, and the renewable share. "
    "Two active contracts cannot cover the same meter and "
    "utility over overlapping dates.",
)


CIP_CHEMICAL_LOT = area.declare(
    "cip_chemical_lot",
    choice("chemical", "caustic", "acid", "sanitiser", "detergent", required=True),
    text("supplier"),
    date_field("received_on", required=True, help="date this cip chemical lot was received"),
    ml("quantity_ml", required=True, minimum=1),
    bp("concentration_bp", required=True, minimum=1, maximum=10000),
    date_field("expires_on", required=True, help="expires on of this cip chemical lot"),
    flow="active>depleted|expired|quarantined; quarantined>active|expired; depleted>active",
    summary="One delivered lot of CIP chemical at a stated strength. "
    "Doses draw it down cumulatively; reaching zero depletes it, "
    "and voiding a dose can return it to active. Expiry must "
    "follow receipt.",
)

CHEMICAL_DOSE = area.declare(
    "chemical_dose",
    ref("cip_cycle", "cip_cycle", required=True),
    ref("chemical_lot", "cip_chemical_lot", required=True),
    ml("dosed_ml", required=True, minimum=1),
    ml("solution_volume_ml", required=True, minimum=1),
    bp("target_concentration_bp", required=True, minimum=1, maximum=10000),
    flow="recorded>void",
    summary="Chemical dosed into one CIP cycle solution. Achieved "
    "concentration is lot strength times dosed volume over "
    "solution volume and must land within ten percent of target; "
    "cumulative doses may not exceed the lot quantity.",
)

EQUIPMENT_DOWNTIME = area.declare(
    "equipment_downtime",
    ref("equipment", "equipment", required=True, help="equipment for this equipment downtime"),
    date_field("started_on", required=True, help="date this equipment downtime was started"),
    text("started_at", required=True, help="started at of this equipment downtime"),
    date_field("ended_on", help="ended on of this equipment downtime"),
    text("ended_at", help="ended at of this equipment downtime"),
    choice(
        "cause",
        "breakdown",
        "planned_maintenance",
        "changeover",
        "cleaning",
        "utility_outage",
        "waiting_material",
        required=True,
    ),
    ml("production_lost_ml", minimum=0, default=0),
    text("notes", help="notes of this equipment downtime"),
    flow="open>closed|void",
    summary="One equipment stoppage from start to end date-time. "
    "An item may hold only one open stoppage, closing requires "
    "an end after the start, and duration is reported in exact "
    "minutes by cause and equipment.",
)

BOILER_LOG = area.declare(
    "boiler_log",
    ref("equipment", "equipment", required=True, help="equipment for this boiler log"),
    date_field("logged_on", required=True, help="date this boiler log was logged"),
    count("pressure_kpa", required=True, minimum=0, help="pressure kpa of this boiler log"),
    bp("water_level_bp", required=True, minimum=0, maximum=10000),
    count("blowdown_minutes", minimum=0, default=0),
    ml("treatment_ml", minimum=0, default=0),
    text("operator"),
    flow="recorded>void",
    summary="One boiler house log entry: steam pressure, water "
    "level, blowdown, and treatment chemical. Only boiler "
    "equipment accepts boiler logs; reports flag pressure and "
    "level outside their operating bands.",
)
