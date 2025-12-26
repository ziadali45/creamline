"""Entity registry: groups, lifecycle flows, spec loading.

Declarations carry shape; this module owns the collection of them —
duplicate refusal, area registrars, the flow-string grammar, and
loading spec modules in their declared order.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from creamline.declarations import Entity, Field, derived_help
from creamline.errors import ValidationError


@dataclass
class Registry:
    """All declared entities; duplicate registration is refused."""

    entities: dict[str, Entity] = field(default_factory=dict)
    groups: dict[str, str] = field(default_factory=dict)

    def group(self, name: str, summary: str) -> None:
        existing = self.groups.get(name)
        if existing is not None and existing != summary:
            raise ValidationError("duplicate_group", f"group {name!r} already declared")
        self.groups[name] = summary

    def add(self, entity: Entity) -> Entity:
        if entity.name in self.entities:
            raise ValidationError("duplicate_entity", f"entity {entity.name!r} already declared")
        if entity.group not in self.groups:
            raise ValidationError(
                "unknown_group", f"entity {entity.name!r} uses undeclared group {entity.group!r}"
            )
        tables = {item.table_name() for item in self.entities.values()}
        if entity.table_name() in tables:
            raise ValidationError(
                "duplicate_table", f"table {entity.table_name()!r} already declared"
            )
        if entity.initial not in entity.states:
            raise ValidationError(
                "bad_initial_state", f"entity {entity.name!r}: initial state not in states"
            )
        names = [item.name for item in entity.fields]
        if len(names) != len(set(names)):
            raise ValidationError("duplicate_field", f"entity {entity.name!r} repeats a field")
        reserved = {"id", "code", "status", "version", "created_at", "updated_at", "created_by"}
        clash = reserved.intersection(names)
        if clash:
            raise ValidationError(
                "reserved_field", f"entity {entity.name!r} redeclares reserved {sorted(clash)}"
            )
        self.entities[entity.name] = entity
        return entity

    def area(self, name: str, summary: str) -> AreaRegistrar:
        self.group(name, summary)
        return AreaRegistrar(self, name)

    def get(self, name: str) -> Entity:
        entity = self.entities.get(name)
        if entity is None:
            raise ValidationError("unknown_entity", f"unknown entity {name!r}")
        return entity

    def in_group(self, group: str) -> list[Entity]:
        return [item for item in self.entities.values() if item.group == group]


def parse_flow(spec: str) -> tuple[tuple[str, ...], str, tuple[tuple[str, tuple[str, ...]], ...]]:
    """Parse a lifecycle flow string into states, initial, transitions.

    ``"draft>approved|terminated; approved>active|terminated"`` reads
    as: draft may move to approved or terminated, approved may move
    to active or terminated; states never named as a source are
    final. The first source is the initial state. One line in a
    declaration replaces a states tuple plus a transitions tuple,
    and the two can never disagree.
    """
    transitions: list[tuple[str, tuple[str, ...]]] = []
    states: list[str] = []
    clauses = [part.strip() for part in spec.split(";") if part.strip()]
    for clause in clauses:
        source, _, targets = clause.partition(">")
        source = source.strip()
        target_tuple = tuple(t.strip() for t in targets.split("|") if t.strip())
        if not source or not target_tuple:
            raise ValidationError("bad_flow", f"flow clause {clause!r} needs source>targets")
        transitions.append((source, target_tuple))
        if source not in states:
            states.append(source)
    # Final states (targets never named as a source) come last, in
    # first-appearance order, matching hand-written states tuples.
    for _, target_tuple in transitions:
        for state in target_tuple:
            if state not in states:
                states.append(state)
    if not transitions:
        raise ValidationError("bad_flow", "flow spec declares no transitions")
    return tuple(states), transitions[0][0], tuple(transitions)


def entity(
    name: str, fields: tuple[Field, ...], *, flow: str = "", summary: str = "", table: str = ""
) -> Entity:
    """Declare an entity compactly; the area registrar fills the group.

    Without a flow the default active/archived lifecycle applies.
    Fields without stated help take the derived formula (see
    ``derived_help``), choice fields excepted.
    """
    if flow:
        states, initial, transitions = parse_flow(flow)
    else:
        states, initial, transitions = ("active", "archived"), "active", ()
    fields = tuple(
        item if item.help or item.kind == "choice" else replace(item, help=derived_help(name, item))
        for item in fields
    )
    return Entity(
        name=name,
        group="",
        fields=fields,
        states=states,
        initial=initial,
        transitions=transitions,
        table=table,
        summary=summary,
    )


class AreaRegistrar:
    """Registers entities into one group without repeating its name."""

    def __init__(self, registry: Registry, group: str) -> None:
        self._registry = registry
        self._group = group

    def add(self, declared: Entity) -> Entity:
        return self._registry.add(replace(declared, group=self._group))

    def declare(
        self,
        name: str,
        *fields: Field,
        flow: str,
        summary: str = "",
        table: str = "",
    ) -> Entity:
        """Declare one entity: name, its fields, lifecycle, summary.

        Spec modules read as a table of declarations through this one
        call; ``entity()`` plus ``add()`` remains for programmatic use.
        Every declaration states its lifecycle explicitly: register
        entities pass ``flow=""`` for active/archived, record entities
        ``flow="recorded>void"``, everything else its own flow. There
        is no default flow to hide behind.
        """
        return self.add(entity(name, fields, flow=flow, summary=summary, table=table))


REGISTRY = Registry()

# Spec modules in load order; each registers its group and entities.
# Areas append their module here in the commit that lands the specs.
SPEC_MODULES: tuple[str, ...] = (
    "specs_access",
    "specs_suppliers",
    "specs_intake",
    "specs_storage",
    "specs_vats",
    "specs_moulding",
    "specs_aging",
    "specs_grading",
    "specs_packaging",
    "specs_sales",
    "specs_safety",
    "specs_operations",
    "specs_dairy",
    "specs_distribution",
    "specs_market",
    "specs_procurement",
    "specs_compliance",
    "specs_environment",
    "specs_visitors",
    "specs_visitor_ops",
    "specs_workforce",
    "specs_finance",
    "specs_quality",
    "specs_recipes",
    "specs_planning",
    "specs_workshop",
    "specs_commercial",
    "specs_retail",
)

_loaded = False


def load_all() -> Registry:
    """Import every spec module once so the registry is complete."""
    global _loaded
    if not _loaded:
        import importlib

        REGISTRY.group("system", "health, metrics, audit, export, import, backup")

        for module in SPEC_MODULES:
            importlib.import_module(f"creamline.{module}")
        _loaded = True
    return REGISTRY
