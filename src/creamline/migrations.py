"""Append-only frozen migrations with checksums.

Each migration is a module holding literal DDL statements. Once a
migration has applied to a database its text must never change: the
checksum recorded at apply time is checked on every open, and a
mismatch refuses to open rather than guessing. New schema arrives
as a new numbered migration, never as an edit to an old one.
"""

from __future__ import annotations

import hashlib
import importlib
import sqlite3

from creamline.errors import EnvironmentError_
from creamline.schema import AUDIT_DDL, META_DDL

# (version, module) in apply order. Versions are contiguous from 1;
# contiguity is checked before anything applies.
MIGRATIONS: tuple[tuple[int, str], ...] = (
    (1, "migrations_access"),
    (2, "migrations_suppliers"),
    (3, "migrations_intake"),
    (4, "migrations_storage"),
    (5, "migrations_vats"),
    (6, "migrations_moulding"),
    (7, "migrations_aging"),
    (8, "migrations_grading"),
    (9, "migrations_packaging"),
    (10, "migrations_sales"),
    (11, "migrations_safety"),
    (12, "migrations_operations"),
    (13, "migrations_dairy"),
    (14, "migrations_distribution"),
    (15, "migrations_market"),
    (16, "migrations_procurement"),
    (17, "migrations_compliance"),
    (18, "migrations_environment"),
    (19, "migrations_visitors"),
    (20, "migrations_workforce"),
    (21, "migrations_finance"),
    (22, "migrations_quality"),
    (23, "migrations_recipes"),
    (24, "migrations_planning"),
    (25, "migrations_workshop"),
    (26, "migrations_commercial"),
    (27, "migrations_route_stops"),
    (28, "migrations_wheel_movements"),
    (29, "migrations_carbon"),
    (30, "migrations_atp_swabs"),
    (31, "migrations_consignment_lines"),
    (32, "migrations_retail"),
    (33, "migrations_calibrations"),
    (34, "migrations_standing_orders"),
    (35, "migrations_payment_plans"),
    (36, "migrations_brine_tests"),
    (37, "migrations_whey_contracts"),
    (38, "migrations_culture_propagations"),
    (39, "migrations_pallet_movements"),
    (40, "migrations_energy_contracts"),
    (41, "migrations_label_reprints"),
    (42, "migrations_affinage_depth"),
    (43, "migrations_dairy_lines"),
    (44, "migrations_safety_actions"),
    (45, "migrations_operations_plant"),
    (46, "migrations_distribution_fleet"),
    (47, "migrations_market_club"),
    (48, "migrations_finance_close"),
    (49, "migrations_workforce_depth"),
    (50, "migrations_environment_depth"),
    (51, "migrations_visitors_depth"),
    (52, "migrations_procurement_depth"),
    (53, "migrations_quality_depth"),
    (54, "migrations_retail_depth"),
    (55, "migrations_planning_depth"),
    (56, "migrations_commercial_depth"),
    (57, "migrations_recipes_depth"),
    (58, "migrations_workshop_depth"),
    (59, "migrations_milk_payment"),
    (60, "migrations_yield_depth"),
    (61, "migrations_haccp_monitoring"),
    (62, "migrations_cip_validation"),
    (63, "migrations_cold_chain_depth"),
    (64, "migrations_fulfilment_depth"),
    (65, "migrations_export_packs"),
    (66, "migrations_finance_ageing"),
    (67, "migrations_training_depth"),
    (68, "migrations_effluent_consents"),
    (69, "migrations_supply_agreements"),
    (70, "migrations_retail_depth_two"),
    (71, "migrations_affinage_panels"),
    (72, "migrations_visitor_operations"),
    (73, "migrations_quality_lab"),
    (74, "migrations_supplier_statements"),
)


def _statements(module_name: str) -> tuple[str, ...]:
    module = importlib.import_module(f"creamline.{module_name}")
    statements = module.STATEMENTS
    return tuple(str(item) for item in statements)


def checksum(statements: tuple[str, ...]) -> str:
    joined = "\n".join(statements)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def check_contiguous() -> None:
    versions = [version for version, _ in MIGRATIONS]
    if versions != list(range(1, len(versions) + 1)):
        raise EnvironmentError_(
            "migration_gap", f"migration versions must be contiguous from 1, got {versions}"
        )


def applied_versions(conn: sqlite3.Connection) -> dict[int, str]:
    conn.execute(META_DDL)
    rows = conn.execute(
        "SELECT key, value FROM schema_meta WHERE key LIKE 'migration:%'"
    ).fetchall()
    applied: dict[int, str] = {}
    for key, value in rows:
        applied[int(str(key).split(":", 1)[1])] = str(value)
    return applied


def current_version(conn: sqlite3.Connection) -> int:
    applied = applied_versions(conn)
    return max(applied) if applied else 0


def apply_migrations(conn: sqlite3.Connection) -> int:
    """Apply pending migrations atomically; verify landed checksums.

    Returns the schema version after applying. A checksum mismatch
    on an already-applied migration means the frozen text changed
    after landing, which would lock existing databases out of their
    own history, so opening is refused with the version named.
    """
    check_contiguous()
    conn.execute(AUDIT_DDL)
    applied = applied_versions(conn)
    for version, module_name in MIGRATIONS:
        statements = _statements(module_name)
        digest = checksum(statements)
        recorded = applied.get(version)
        if recorded is not None:
            if recorded != digest:
                raise EnvironmentError_(
                    "migration_checksum",
                    f"migration {version} ({module_name}) changed after it was applied; "
                    "restore the frozen text or add a new migration",
                )
            continue
        conn.execute("BEGIN IMMEDIATE")
        try:
            for statement in statements:
                conn.execute(statement)
            conn.execute(
                "INSERT INTO schema_meta (key, value) VALUES (?, ?)",
                (f"migration:{version}", digest),
            )
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    return current_version(conn)
