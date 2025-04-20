"""Domain hook registry: where cross-entity rules attach.

Declarations carry shape; rules that need other records (capacity,
balances, ordering, segregation beyond the default) register here
from domain modules. The store calls hooks inside the write
transaction, so a rule that reads state and then writes cannot race
another writer between the check and the write.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from creamline.declarations import Record, Value
from creamline.store_api import Store

# validate(store, values, existing) -> None, raising typed errors.
# ``existing`` is None on create and the stored record on update.
ValidateHook = Callable[["Store", dict[str, Value], Record | None], None]
# validate_create(store, values) -> None: rules that only bind at
# creation (capacity, cumulative totals against siblings) state
# that in the registration instead of re-checking ``existing``
# in every validator body.
ValidateCreateHook = Callable[["Store", dict[str, Value]], None]
# transition(store, record, target_state, actor) -> None.
TransitionHook = Callable[["Store", Record, str, str], None]
# after(store, record, actor) -> None, still inside the transaction.
AfterHook = Callable[["Store", Record, str], None]


@dataclass
class Hooks:
    validate: ValidateHook | None = None
    validate_create: ValidateCreateHook | None = None
    before_transition: TransitionHook | None = None
    after_create: AfterHook | None = None
    after_transition: AfterHook | None = None


_HOOKS: dict[str, Hooks] = {}


def register(
    entity: str,
    *,
    validate: ValidateHook | None = None,
    validate_create: ValidateCreateHook | None = None,
    before_transition: TransitionHook | None = None,
    after_create: AfterHook | None = None,
    after_transition: AfterHook | None = None,
) -> None:
    """Attach hooks to an entity; double registration is a bug.

    Hooks are named at the registration row —
    ``register("pallet", validate_create=_pallet_validate)`` —
    so an area states which seams it binds without wrapping
    every row in a Hooks(...) construction.
    """
    if entity in _HOOKS:
        raise ValueError(f"hooks already registered for {entity!r}")
    _HOOKS[entity] = Hooks(
        validate=validate,
        validate_create=validate_create,
        before_transition=before_transition,
        after_create=after_create,
        after_transition=after_transition,
    )


def hooks_for(entity: str) -> Hooks:
    return _HOOKS.get(entity, Hooks())


def registered_entities() -> tuple[str, ...]:
    return tuple(sorted(_HOOKS))


DOMAIN_MODULES: tuple[str, ...] = (
    "domain_access",
    "domain_suppliers",
    "domain_intake",
    "domain_storage",
    "domain_vats",
    "domain_moulding",
    "domain_aging",
    "domain_affinage",
    "domain_grading",
    "domain_packaging",
    "domain_sales",
    "domain_standing_orders",
    "domain_safety",
    "domain_safety_actions",
    "domain_safety_hygiene",
    "domain_operations",
    "domain_operations_plant",
    "domain_energy",
    "domain_dairy",
    "domain_dairy_lines",
    "domain_distribution",
    "domain_distribution_fleet",
    "domain_procurement",
    "domain_compliance",
    "domain_environment",
    "domain_visitors",
    "domain_workforce",
    "domain_finance",
    "domain_quality",
    "domain_recipes",
    "domain_planning",
    "domain_workshop",
    "domain_commercial",
    "domain_retail",
    "domain_market_club",
    "domain_finance_close",
    "domain_workforce_depth",
    "domain_environment_depth",
    "domain_visitors_depth",
    "domain_procurement_depth",
    "domain_quality_depth",
    "domain_retail_depth",
    "domain_planning_depth",
    "domain_commercial_depth",
    "domain_recipes_depth",
    "domain_workshop_depth",
    "domain_milk_payment",
    "domain_milk_payment_reports",
    "domain_milk_payment_rules",
    "domain_yield_depth",
    "domain_yield_reports",
    "domain_mass_balance",
    "domain_affinage_forecast",
    "domain_haccp_monitoring",
    "domain_haccp_reports",
    "domain_cip_validation",
    "domain_cip_reports",
    "domain_cold_chain",
    "domain_cold_chain_reports",
    "domain_fulfilment",
    "domain_fulfilment_reports",
    "domain_export_packs",
    "domain_finance_ageing",
    "domain_training",
    "domain_effluent",
    "domain_agreements",
    "domain_retail_ops",
    "domain_affinage_panels",
    "domain_visitor_ops",
    "domain_quality_lab",
    "domain_supplier_statements",
    "domain_deviation_closure",
    "domain_recall_readiness",
)

_loaded = False


def load_domain() -> None:
    """Import domain modules once so their hooks register."""
    global _loaded
    if not _loaded:
        import importlib

        for module in DOMAIN_MODULES:
            importlib.import_module(f"creamline.{module}")
        _loaded = True
