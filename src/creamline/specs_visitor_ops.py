"""Visitor operations declarations: guides, incidents, passes."""

from creamline.declarations import (
    SEVERITIES,
    choice,
    count,
    date_field,
    integer,
    ref,
    text,
)
from creamline.registry import REGISTRY

area = REGISTRY.area("visitors", "creamery tours and tastings, export consignments and documents")

TOUR_GUIDE = area.declare(
    "tour_guide",
    text("name", required=True, help="guide name"),
    text("languages", required=True, help="languages the guide leads in"),
    count("max_group_size", required=True, minimum=1, maximum=60),
    integer("hourly_rate_cents", minimum=0, default=0, help="guide cost per hour"),
    flow="active>retired",
    summary="One tour guide with languages and group ceiling. "
    "Assignments refuse parties above the ceiling and overlaps "
    "inside the ninety-minute tour window.",
)

GUIDE_ASSIGNMENT = area.declare(
    "guide_assignment",
    ref("guide", "tour_guide", required=True, help="guide leading the tour"),
    date_field("tour_on", required=True, help="tour date"),
    text("starts_at", required=True, help="start time HH:MM"),
    count("party_size", required=True, minimum=1, help="visitors in the party"),
    text("language", required=True, help="language the tour runs in"),
    flow="assigned>completed|cancelled",
    summary="One guide leading one party. The guide is active, "
    "the party fits their ceiling, the language is one they "
    "lead in, and tours never overlap for the same guide.",
)

VISITOR_INCIDENT = area.declare(
    "visitor_incident",
    date_field("occurred_on", required=True, help="date of the incident"),
    text("location", required=True, help="where it happened"),
    choice(
        "kind",
        "slip",
        "fall",
        "allergen",
        "complaint",
        "lost_property",
        required=True,
    ),
    choice("severity", *SEVERITIES, required=True),
    text("description", required=True, help="what happened"),
    flow="reported>investigating|resolved; investigating>resolved",
    summary="One visitor incident from report to resolution. "
    "Major and critical incidents pass through investigation "
    "before resolving; the register names what is still open.",
)

SEASON_PASS = area.declare(
    "season_pass",
    text("holder_name", required=True, help="pass holder"),
    date_field("valid_from", required=True, help="first valid day"),
    date_field("valid_to", required=True, help="last valid day"),
    count("visits_allowed", required=True, minimum=1, help="visits bought"),
    count("visits_used", minimum=0, default=0, help="visits taken"),
    integer("price_cents", minimum=0, default=0, help="pass price"),
    flow="active>expired|revoked",
    summary="One season pass with a visit allowance. Visits "
    "decrement the allowance atomically and refuse beyond it "
    "or outside validity; one active pass per holder.",
)

PASS_VISIT = area.declare(
    "pass_visit",
    ref("season_pass", "season_pass", required=True, help="pass presented"),
    date_field("visited_on", required=True, help="visit date"),
    count("party_size", required=True, minimum=1, help="people admitted"),
    flow="recorded>void",
    summary="One season-pass visit. Recording consumes one visit "
    "from the allowance whatever the party size; voiding "
    "restores it exactly.",
)
