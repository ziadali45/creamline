"""Shared fixtures: isolated store, in-process CLI runner, seeding.

Tests seed through the store/domain creators (never raw SQL) except
where a test's subject is corruption itself, such as audit-chain
tampering. The CLI runner drives the real ``main()`` entry point
and captures exit code, stdout, and stderr separately.
"""

from __future__ import annotations

import io
import json
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from creamline.cli import main
from creamline.errors import CreamlineError
from creamline.store import Store

ADMIN = "ada"
MAKER = "mia"
QA = "quinn"
VIEWER = "vic"


@pytest.fixture()
def store(tmp_path: Path) -> Iterator[Store]:
    instance = Store(tmp_path / "creamline.db")
    yield instance
    instance.close()


class SeedStore(Store):
    """Store with bound seeding verbs, so tests state only what varies."""

    def make(self, entity: str, code: str, actor: str = MAKER, **values: Any) -> Any:
        return self.create(entity, code, values, actor)

    def move(self, entity: str, code: str, target: str, actor: str = MAKER) -> Any:
        return self.transition(entity, code, target, actor)

    def update(  # type: ignore[override]
        self,
        entity: str,
        code: str,
        changes: dict[str, Any] | None = None,
        actor: str = MAKER,
        *,
        expected_version: int | None = None,
        **fields: Any,
    ) -> Any:
        """Patch fields as kwargs: ``seeded.update("pack", "p-1", seal_number="S")``."""
        return super().update(
            entity, code, {**(changes or {}), **fields}, actor, expected_version=expected_version
        )


@pytest.fixture()
def seeded(tmp_path: Path) -> Iterator[SeedStore]:
    """Store with an admin, a maker, a QA actor, and a viewer."""
    instance = SeedStore(tmp_path / "creamline.db")
    for code, role in ((ADMIN, "admin"), (MAKER, "maker"), (QA, "qa"), (VIEWER, "viewer")):
        instance.create("actor", code, {"display_name": code.title(), "role": role}, "bootstrap")
    yield instance
    instance.close()


@dataclass
class Result:
    code: int
    out: str
    err: str

    def json(self) -> Any:
        return json.loads(self.out)


def _flag_argv(args: tuple[str, ...], flags: dict[str, Any]) -> list[str]:
    """Positional args plus kwargs as ``--kebab`` flag pairs, in order.

    A trailing underscore is stripped so ``from_=`` reaches the
    ``--from`` flag Python keywords would otherwise block.
    """
    argv = list(args)
    for field, value in flags.items():
        flag = field[:-1] if field.endswith("_") else field
        argv += [f"--{flag.replace('_', '-')}", str(value)]
    return argv


class Cli:
    """Drive creamline's main() against one database file."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def run(
        self,
        *args: str,
        actor: str | None = ADMIN,
        json_output: bool = False,
        env: dict[str, str] | None = None,
    ) -> Result:
        argv = ["--db", str(self.db_path)]
        if actor:
            argv += ["--actor", actor]
        if json_output:
            argv.append("--json")
        argv += list(args)
        previous = {key: os.environ.get(key) for key in (env or {})}
        for key, value in (env or {}).items():
            os.environ[key] = value
        stdout, stderr = io.StringIO(), io.StringIO()
        try:
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(argv)
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        return Result(code=code, out=stdout.getvalue(), err=stderr.getvalue())

    def ok(self, *args: str, **kwargs: Any) -> Result:
        result = self.run(*args, **kwargs)
        assert result.code == 0, f"{args} -> {result.code}: {result.err}\n{result.out}"
        return result

    def add(
        self,
        group_name: str,
        entity_name: str,
        code: str,
        actor: str | None = MAKER,
        **fields: Any,
    ) -> Result:
        """Add one record through the generic CLI, fields as kwargs.

        Parameter names avoid colliding with record field names such
        as ``area`` on a HACCP check.
        """
        return self.ok(*self._add_argv(group_name, entity_name, code, fields), actor=actor)

    @staticmethod
    def _add_argv(
        group_name: str, entity_name: str, code: str, fields: dict[str, Any]
    ) -> list[str]:
        argv = [group_name, entity_name, "add", "--code", code]
        for name, value in fields.items():
            argv += [f"--{name.replace('_', '-')}", str(value)]
        return argv

    def json(self, *args: str, **kwargs: Any) -> Any:
        """Run a command and return its parsed JSON payload.

        Extra kwargs become ``--kebab`` flags in order, exactly as
        on the group-bound runner; ``actor`` and ``env`` pass
        through to the runner instead of becoming flags.
        """
        actor = kwargs.pop("actor", ADMIN)
        env = kwargs.pop("env", None)
        return self.ok(*_flag_argv(args, kwargs), actor=actor, json_output=True, env=env).json()

    def group(self, name: str) -> GroupCli:
        """Bound runner for one command group: ``retail.add(...)``."""
        return GroupCli(self, name)

    def add_actor(self, code: str = ADMIN, role: str = "admin") -> Result:
        return self.add("access", "actor", code, display_name=code.title(), role=role, actor=None)


class GroupCli:
    """CLI calls bound to one group, so tests state the group once."""

    def __init__(self, cli: Cli, group: str) -> None:
        self._cli = cli
        self._group = group

    def add(self, entity_name: str, code: str, **fields: Any) -> Result:
        return self._cli.add(self._group, entity_name, code, **fields)

    def try_add(
        self,
        entity_name: str,
        code: str,
        actor: str | None = MAKER,
        env: dict[str, str] | None = None,
        **fields: Any,
    ) -> Result:
        """Add without asserting success, for refusal tests."""
        argv = self._cli._add_argv(self._group, entity_name, code, fields)
        return self._cli.run(*argv, actor=actor, env=env)

    def command(self, name: str, **fields: Any) -> Result:
        """Run one flag-pair command: ``access.command("issue-token", code=...)``.

        Field names become ``--kebab`` flags in order; ``actor`` and
        ``env`` pass through to the runner instead of becoming flags.
        """
        actor = fields.pop("actor", ADMIN)
        env = fields.pop("env", None)
        json_output = fields.pop("json_output", False)
        argv = [name]
        for field, value in fields.items():
            argv += [f"--{field.replace('_', '-')}", str(value)]
        return self.ok(*argv, actor=actor, env=env, json_output=json_output)

    def json(self, *args: str, **kwargs: Any) -> Any:
        """JSON command; extra kwargs become ``--kebab`` flags in order."""
        actor = kwargs.pop("actor", ADMIN)
        env = kwargs.pop("env", None)
        return self._cli.json(self._group, *_flag_argv(args, kwargs), actor=actor, env=env)

    def run(self, *args: str, **kwargs: Any) -> Result:
        return self._cli.run(self._group, *args, **kwargs)

    def ok(self, *args: str, **kwargs: Any) -> Result:
        return self._cli.ok(self._group, *args, **kwargs)


@pytest.fixture()
def cli(tmp_path: Path) -> Cli:
    return Cli(tmp_path / "creamline.db")


@pytest.fixture()
def cli_admin(cli: Cli) -> Cli:
    cli.add_actor(ADMIN, "admin")
    cli.add_actor(MAKER, "maker")
    cli.add_actor(QA, "qa")
    cli.add_actor(VIEWER, "viewer")
    return cli


def seed(
    store: Store,
    entity: str,
    code: str,
    defaults: dict[str, Any],
    overrides: dict[str, Any] | None = None,
    actor: str = MAKER,
) -> Any:
    """Seed one record from a defaults table plus per-test overrides.

    Area seed helpers state their defaults once through this; call
    sites then name only what varies, instead of repeating the full
    field list at every seeding.
    """
    return store.create(entity, code, {**defaults, **(overrides or {})}, actor)


def seeder(
    entity: str,
    defaults: dict[str, Any],
    code: str | None = None,
    needs: tuple[Callable[[Store], None], ...] = (),
) -> Callable[..., Any]:
    """Build a seed helper from an entity defaults table.

    ``seed_transfer = seeder("silo_transfer", {...}, code="fill-1")``
    then ``seed_transfer(seeded, volume_ml=5)`` states only what
    varies. One factory shape instead of a copied helper per entity.
    ``needs`` are ensure-callables for prerequisite records, so call
    sites never restate the prerequisite seeding sequence. A call
    site may name ``actor=`` when the seeding actor is part of the
    scenario (a QA-issued notice), exactly as ``SeedStore.make``.
    """

    def seed_one(
        store: Store, record_code: str | None = None, *, actor: str = MAKER, **overrides: Any
    ) -> Any:
        for ensure in needs:
            ensure(store)
        return seed(store, entity, record_code or code or "", defaults, overrides, actor)

    return seed_one


seed_customer = seeder("customer", {"name": "Deli Co"}, code="deli")

# Cheese vats are seeded by the planning, yield, and mass-balance tests;
# vat-1 at two million millilitres is the shared fixture.
seed_vat = seeder("cheese_vat", {"name": "Vat 1", "capacity_ml": 2_000_000}, code="vat-1")


def ensure_customer(store: Store) -> None:
    """Seed the deli customer once; prerequisite for customer-bound rows."""
    if store.find("customer", "deli") is None:
        seed_customer(store)


seed_equipment = seeder(
    "equipment",
    {
        "name": "Pasteuriser 1",
        "kind": "pasteuriser",
        "location": "make room",
        "service_interval_days": 90,
    },
    code="past-1",
)


def ensure_equipment(store: Store) -> None:
    """Seed the pasteuriser once; prerequisite for equipment-bound rows."""
    if store.find("equipment", "past-1") is None:
        seed_equipment(store)


# Yield records are seeded by both the grading exactness tests and
# the carbon-intensity report; the measured batch is one fixture.
seed_yield_record = seeder(
    "yield_record",
    {
        "batch": "batch-1",
        "recorded_on": "2026-06-03",
        "milk_volume_ml": 4_000_000,
        "cheese_grams": 420_000,
    },
)

# Rejection notices are seeded by the intake and supplier-scorecard
# tests; each call states its intake, reason, and date.
seed_rejection_notice = seeder("rejection_notice", {"disposition": "returned"})


def make(store: Store, entity: str, code: str, actor: str = MAKER, **values: Any) -> Any:
    """One-line record seeding through the store's real create path."""
    return store.create(entity, code, values, actor)


def move(store: Store, entity: str, code: str, target: str, actor: str = MAKER) -> Any:
    return store.transition(entity, code, target, actor)


def add_active_supplier(cli: Cli, code: str = "hill-farm", name: str = "Hill Farm") -> None:
    """Seed one active supplier through the real CLI."""
    cli.add("suppliers", "supplier", code, name=name)
    cli.ok("suppliers", "supplier", "transition", code, "active")


def add_equipment(cli: Cli, code: str = "past-1") -> None:
    """Seed the pasteuriser through the real CLI."""
    cli.add("operations", "equipment", code, name="Pasteuriser 1", kind="pasteuriser")


LOAD_DEFAULTS: dict[str, Any] = {
    "supplier": "hill-farm",
    "received_on": "2026-06-01",
    "volume_ml": 4_200_000,
    "temperature_mdeg": 4200,
    "fat_bp": 390,
    "protein_bp": 330,
    "somatic_cell_count": 180_000,
    "bacterial_count": 40_000,
    "antibiotic": "negative",
}


def add_load(cli: Cli, code: str = "load-001", **fields: Any) -> None:
    """Seed one acceptable milk load through the real CLI."""
    cli.add("intake", "milk-intake", code, **{**LOAD_DEFAULTS, **fields})


@contextmanager
def refuses(code: str | None = None) -> Iterator[pytest.ExceptionInfo[CreamlineError]]:
    """Assert the block refuses with a typed error, exact code if given."""
    with pytest.raises(CreamlineError) as caught:
        yield caught
    if code is not None:
        assert caught.value.code == code


def refuses_period(call: Callable[[], object]) -> None:
    """A malformed period refuses typed; it never silently widens."""
    with refuses("invalid_period"):
        call()


def refuses_segregation(call: Callable[[], object]) -> None:
    """The maker may not approve their own record; a second actor must."""
    with refuses("segregation_of_duties"):
        call()


def dist(count: int, total: int, mean: int, median: int, low: int, high: int) -> dict:
    """Expected distribution dict, stated once for analytics tests."""
    return {"count": count, "total": total, "mean": mean, "median": median,
            "min": low, "max": high}  # fmt: skip


def section(report: dict[str, object], name: str) -> dict[str, object]:
    """One report section as a dict, asserted rather than cast."""
    found = report[name]
    assert isinstance(found, dict)
    return found
