"""Aging commands: summary, due tasks, wheel information."""

from __future__ import annotations

from datetime import date

from creamline.commands import (
    ON_ARG,
    Context,
    code_arg,
    date_value,
    read_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_affinage import cave_excursions, defect_register, wheel_weight_curve
from creamline.domain_affinage_forecast import affinage_forecast_report
from creamline.domain_affinage_integrity import affinage_integrity_report
from creamline.domain_affinage_panels import (
    cave_health_report,
    panel_report,
    reservation_register,
)
from creamline.domain_affinage_task_analytics import affinage_task_analytics_report
from creamline.domain_aging import (
    aging_inventory,
    aging_summary,
    wheel_history,
    wheel_info,
)
from creamline.domain_cave_analytics import cave_climate_report
from creamline.domain_panel_analytics import panel_analytics_report
from creamline.domain_rind_analytics import rind_care_report

aging = area_commands("aging")


aging.summary("room utilisation, wheels, tasks due today", aging_summary, dated=True)


@read_command(
    "aging", "due-tasks", "pending affinage tasks due on or before a date", args=(ON_ARG,)
)
def due_tasks(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    report = aging_summary(ctx.store, on)
    return {
        "on": on.isoformat(),
        "tasks_due": report["tasks_due"],
        "count": report["tasks_due_count"],
    }


@read_command(
    "aging",
    "wheel-info",
    "age, ready date, and weight loss for one wheel",
    args=(code_arg("wheel"),),
)
def wheel(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return wheel_info(ctx.store.get("cheese_wheel", str(args["wheel"])), date.today())


aging.code("wheel-history", "room movements recorded for one wheel", "wheel", wheel_history)


aging.dated("inventory", "aging and ready wheels by style and age band", aging_inventory)


aging.code(
    "excursions",
    "cave readings outside room temperature and humidity bands",
    "room",
    cave_excursions,
    help="limit to one aging room code",
    optional=True,
)


aging.dated("defect-register", "unresolved rind defects by severity and type", defect_register)


aging.code(
    "weight-curve",
    "moulding weight and weighings with loss rate for one wheel",
    "wheel",
    wheel_weight_curve,
)

aging.on("reservations", "held wheel reservations and deposits", reservation_register)
aging.on(
    "affinage-forecast",
    "readiness pipeline, weight-loss projection, reservation cover, overdue tasks",
    affinage_forecast_report,
)
aging.period("cave-health", "cave excursions by room and cause", cave_health_report)
aging.code("panel", "panel means, spread, and grade per wheel", "panel", panel_report)
aging.period(
    "panel-analytics",
    "panel completeness, scorer agreement and leniency for a period",
    panel_analytics_report,
)

aging.period(
    "cave-climate",
    "reading deviation, coverage, excursion degree-days and corroboration",
    cave_climate_report,
)

aging.period(
    "rind-care",
    "defect cohort, treatment cover and intervals, movement flow and drift",
    rind_care_report,
)

aging.period(
    "affinage-task-analytics",
    "task completion, lateness, recurrence cover and drift for a period",
    affinage_task_analytics_report,
)

aging.period(
    "affinage-integrity",
    "wheels, care cadence, defects, weighings, reservations and caves",
    affinage_integrity_report,
)
