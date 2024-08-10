"""Compliance area: inspection closure, action stamping, certificate windows."""

from __future__ import annotations

from datetime import date, timedelta

from conftest import Cli, SeedStore, refuses, seed

from creamline.domain_compliance import compliance_summary, expiring_certificates


def seed_inspection(seeded: SeedStore, code: str = "insp-1", **overrides: object) -> None:
    seed(
        seeded,
        "inspection",
        code,
        {
            "inspector": "J. Hart",
            "authority": "Food Standards",
            "inspected_on": "2026-06-01",
            "scope": "make room and cold store",
            "result": "conditional",
            "next_due_on": "2027-06-01",
        },
        overrides,
    )


def seed_certificate(seeded: SeedStore, code: str, **overrides: object) -> None:
    seed(
        seeded,
        "certificate",
        code,
        {
            "kind": "food_safety",
            "issuer": "CertBody",
            "reference": "CB-1",
            "issued_on": "2026-01-01",
            "expires_on": "2027-01-01",
        },
        overrides,
    )


def test_conditional_inspection_closes_only_when_actions_done(
    seeded: SeedStore,
) -> None:
    seed_inspection(seeded)
    seeded.make(
        "compliance_action",
        "act-1",
        inspection="insp-1",
        description="Replace cold-store door seal",
        due_on="2026-06-15",
        owner="mia",
    )
    with refuses("inspection_actions_open"):
        seeded.move("inspection", "insp-1", "closed")
    seeded.move("compliance_action", "act-1", "done")
    action = seeded.get("compliance_action", "act-1")
    assert action["done_on"] == date.today().isoformat()
    assert seeded.move("inspection", "insp-1", "closed")["status"] == "closed"


def test_pass_inspection_closes_without_actions(seeded: SeedStore) -> None:
    seed_inspection(seeded, result="pass")
    assert seeded.move("inspection", "insp-1", "closed")["status"] == "closed"


def test_certificate_window_and_expiry_report(seeded: SeedStore) -> None:
    with refuses("certificate_window"):
        seed_certificate(seeded, "cert-bad", expires_on="2025-12-31")
    today = date(2026, 6, 1)
    seed_certificate(seeded, "cert-soon", expires_on="2026-07-15")
    seed_certificate(seeded, "cert-later", kind="organic", expires_on="2027-06-01")
    seed_certificate(
        seeded, "cert-gone", kind="export_health", issued_on="2025-01-01", expires_on="2026-01-01"
    )
    expiring = expiring_certificates(seeded, today, 60)
    assert [row["code"] for row in expiring] == ["cert-soon"]
    summary = compliance_summary(seeded, today)
    assert summary["expiring_count"] == 1
    assert summary["certificates_by_status"]["active"] == 3


def test_overdue_actions_surface_in_summary(seeded: SeedStore) -> None:
    seed_inspection(seeded, result="fail")
    seeded.make(
        "compliance_action",
        "act-late",
        inspection="insp-1",
        description="Calibrate pasteuriser probe",
        due_on="2026-05-01",
    )
    seeded.make(
        "compliance_action",
        "act-future",
        inspection="insp-1",
        description="Rewrite cleaning rota",
        due_on="2026-12-01",
    )
    summary = compliance_summary(seeded, date(2026, 6, 1))
    assert summary["overdue_count"] == 1
    assert summary["overdue_actions"][0]["code"] == "act-late"  # type: ignore[index]


def test_compliance_cli(cli_admin: Cli) -> None:
    expires = (date.today() + timedelta(days=30)).isoformat()
    cli_admin.add(
        "compliance",
        "certificate",
        "cert-1",
        kind="food_safety",
        issuer="CertBody",
        issued_on="2026-01-01",
        expires_on=expires,
    )
    report = cli_admin.json("compliance", "expiring", "--within-days", "60")
    assert report["count"] == 1
    assert report["certificates"][0]["code"] == "cert-1"
    summary = cli_admin.json("compliance", "summary")
    assert summary["expiring_count"] == 1
    assert summary["overdue_count"] == 0
