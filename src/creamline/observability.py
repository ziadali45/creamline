"""Structured logging, error tracking, and metrics — genuinely used.

structlog emits one JSON line per command outcome when
``CREAMLINE_LOG=json`` (human key=value otherwise), always to
stderr so stdout stays machine-readable. Sentry initialises only
when ``SENTRY_DSN`` is set in the environment; unhandled errors are
captured with the command name and typed error code, never with
record contents or secrets. Prometheus counters increment in the
dispatcher for every command, and the metrics command renders the
registry in exposition format.
"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager

import structlog
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

from creamline.store_api import Store

COMMANDS = Counter(
    "creamline_commands_total",
    "Commands dispatched, by group, command, and outcome",
    ["group", "command", "outcome"],
)
COMMAND_SECONDS = Histogram(
    "creamline_command_seconds",
    "Command wall time in seconds",
    ["group", "command"],
)
RECORDS = Gauge(
    "creamline_records",
    "Records per entity at last metrics refresh",
    ["entity"],
)
MUTATIONS = Counter(
    "creamline_mutations_total",
    "Record mutations by entity and action",
    ["entity", "action"],
)

_configured = False
_sentry_ready = False


def configure_logging() -> None:
    global _configured
    if _configured:
        return
    _configured = True
    renderer: structlog.types.Processor
    if os.environ.get("CREAMLINE_LOG") == "json":
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=False)
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            renderer,
        ],
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=True,
    )


def log() -> structlog.stdlib.BoundLogger:
    configure_logging()
    logger: structlog.stdlib.BoundLogger = structlog.get_logger("creamline")
    return logger


def init_error_tracking() -> bool:
    """Initialise Sentry from the environment; absent DSN is fine."""
    global _sentry_ready
    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn or _sentry_ready:
        return _sentry_ready
    import sentry_sdk

    sentry_sdk.init(dsn=dsn, traces_sample_rate=0.0)
    _sentry_ready = True
    return True


def capture_error(exc: BaseException, group: str, command: str, code: str) -> None:
    if not init_error_tracking():
        return
    import sentry_sdk

    with sentry_sdk.isolation_scope() as scope:
        scope.set_tag("group", group)
        scope.set_tag("command", command)
        scope.set_tag("error_code", code)
        sentry_sdk.capture_exception(exc)


@contextmanager
def observe_command(group: str, command: str) -> Iterator[dict[str, str]]:
    """Time and count one dispatch; the caller records the outcome."""
    outcome: dict[str, str] = {"outcome": "ok"}
    started = time.monotonic()
    try:
        yield outcome
    finally:
        elapsed = time.monotonic() - started
        COMMANDS.labels(group=group, command=command, outcome=outcome["outcome"]).inc()
        COMMAND_SECONDS.labels(group=group, command=command).observe(elapsed)
        log().info(
            "command",
            group=group,
            command=command,
            outcome=outcome["outcome"],
            seconds=round(elapsed, 4),
        )


def record_mutation(entity: str, action: str) -> None:
    MUTATIONS.labels(entity=entity, action=action).inc()


def refresh_record_gauges(counts: dict[str, int]) -> None:
    for entity, amount in counts.items():
        RECORDS.labels(entity=entity).set(amount)


def render_metrics() -> str:
    return generate_latest().decode("utf-8")


def metrics_content_type() -> str:
    return CONTENT_TYPE_LATEST


def run_healthcheck(store: Store) -> tuple[dict[str, object], int]:
    """Run the healthcheck the container and operators invoke.

    One home for the verdict shape: the store reports integrity,
    schema, and counts; this wrapper maps ``ok`` to the process
    exit status and logs the outcome, so the CLI command and any
    future probe cannot disagree about what healthy means.
    """
    report = store.health()
    ok = bool(report["ok"])
    log().info("healthcheck", ok=ok, schema_version=report.get("schema_version"))
    return report, 0 if ok else 1
