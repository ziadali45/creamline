"""Vendor audit analytics: scores, movement, re-audit cover exact."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses
from test_agreements import seed_audit

from creamline.domain_vendor_audit_analytics import vendor_audit_analytics_report

# code, supplies
_VENDORS = [
    ("culture-co", "cultures"),
    ("pack-co", "packaging"),
    ("rennet-co", "rennet"),
    ("ing-co", "ingredients"),
    ("equip-co", "equipment"),
    ("svc-co", "services"),
]  # fmt: skip
# code, vendor, audited_on, auditor, score_bp, findings, final status
_AUDITS = [
    ("p1", "culture-co", "2025-10-01", "quinn", 6200, 5, "recorded"),
    ("p2", "pack-co", "2025-08-01", "mia", 8800, 1, "recorded"),
    ("p3", "rennet-co", "2026-08-10", "leo", 7100, 2, "recorded"),
    ("p4", "ing-co", "2026-08-22", "mia", 7000, 2, "recorded"),
    ("s1", "culture-co", "2026-09-05", "quinn", 7800, 2, "recorded"),
    ("s2", "culture-co", "2026-09-20", "mia", 6600, 6, "recorded"),
    ("s3", "pack-co", "2026-09-10", "quinn", 9100, 0, "recorded"),
    ("s4", "rennet-co", "2026-09-15", "leo", 4800, 9, "recorded"),
    ("s5", "ing-co", "2026-09-25", "quinn", 8400, 5, "recorded"),
    ("s7", "equip-co", "2026-09-12", "leo", 7600, 1, "recorded"),
    ("s6", "pack-co", "2026-09-28", "mia", 5900, 4, "void"),
]  # fmt: skip


def _audit_scenario(seeded: SeedStore) -> dict[str, object]:
    for code, supplies in _VENDORS:
        seeded.make("vendor", code, name=code.title(), supplies=supplies)
    for code, vendor, audited_on, auditor, score, findings, status in _AUDITS:
        seed_audit(seeded, code, vendor=vendor, audited_on=audited_on, auditor=auditor,
                   score_bp=score, findings_count=findings)  # fmt: skip
        if status == "void":
            seeded.move("vendor_audit", code, "void")
    return vendor_audit_analytics_report(seeded, "2026-09")


def test_headline_scores_and_findings_exact(seeded: SeedStore) -> None:
    report = _audit_scenario(seeded)
    assert (report["audits"], report["void_audits"]) == (6, 1)
    assert report["score_bp"] == {"count": 6, "total": 44300, "mean": 7383,
                                  "median": 7700, "min": 4800, "max": 9100}  # fmt: skip
    assert report["score_bands"] == {"below_5000": 1, "5000_6999": 1,
                                     "7000_8499": 3, "8500_plus": 1}  # fmt: skip
    assert (report["weak_audits"], report["weak_bp"]) == (["s4", "s2"], 3333)
    assert report["findings"] == {"count": 6, "total": 23, "mean": 3,
                                  "median": 3, "min": 0, "max": 9}  # fmt: skip
    assert report["zero_finding_audits"] == ["s3"]
    assert (report["weak_mean_findings"], report["strong_mean_findings"]) == (7, 2)
    assert report["weak_without_findings"] == []
    assert report["strong_with_many_findings"] == ["s5"]
    assert (report["vendors_audited"], report["auditor_count"]) == (5, 3)


def test_auditor_cells_exact(seeded: SeedStore) -> None:
    auditors = _audit_scenario(seeded)["auditors"]
    quinn = auditors["cells"]["quinn"]
    assert (quinn["audits"], quinn["mean_score_bp"], quinn["deviation_bp"]) == (3, 8433, 1050)
    assert (quinn["weak"], quinn["mean_findings"], quinn["vendors"]) == (0, 2, 3)
    assert auditors["cells"]["leo"]["deviation_bp"] == -1183
    assert auditors["cells"]["mia"]["mean_score_bp"] == 6600
    assert auditors["repeat_auditors"] == ["leo", "quinn"]
    assert auditors["busiest_auditor"] == {"name": "quinn", "audits": 3, "share_bp": 5000}
    assert auditors["single_auditor_vendors"] == [
        "equip-co", "ing-co", "pack-co", "rennet-co"]  # fmt: skip


def test_vendor_movement_and_timeliness_exact(seeded: SeedStore) -> None:
    vendors = _audit_scenario(seeded)["vendors"]
    culture = vendors["cells"]["culture-co"]
    assert (culture["audits"], culture["latest_score_bp"],
            culture["mean_score_bp"], culture["weak"]) == (2, 6600, 7200, 1)  # fmt: skip
    assert vendors["repeat_vendors"] == ["culture-co"]
    assert vendors["first_ever_audits"] == ["equip-co"]
    assert vendors["improved"] == ["culture-co", "ing-co", "pack-co"]
    assert (vendors["declined"], vendors["unchanged"]) == (["rennet-co"], [])
    assert vendors["biggest_gain"] == {"vendor": "ing-co", "delta_bp": 1400}
    assert vendors["biggest_drop"] == {"vendor": "rennet-co", "delta_bp": -2300}
    assert vendors["reaudit_gap_days"] == {"count": 5, "total": 829, "mean": 165,
                                          "median": 36, "min": 15, "max": 405}  # fmt: skip
    assert vendors["overdue_at_audit"] == [
        {"code": "s1", "vendor": "culture-co", "gap_days": 339, "days_over": 157},
        {"code": "s3", "vendor": "pack-co", "gap_days": 405, "days_over": 40},
    ]  # fmt: skip
    assert vendors["on_time_bp"] == 6000


def test_coverage_previous_and_gaps_exact(seeded: SeedStore) -> None:
    report = _audit_scenario(seeded)
    coverage = report["coverage"]
    assert (coverage["vendors"], coverage["covered"], coverage["cover_bp"]) == (6, 5, 8333)
    assert (coverage["never_audited"], coverage["overdue"]) == (["svc-co"], [])
    assert coverage["due_within_180_days"] == [
        {"vendor": "rennet-co", "next_due_on": "2027-03-16", "days_left": 167},
        {"vendor": "culture-co", "next_due_on": "2027-03-21", "days_left": 172},
    ]  # fmt: skip
    assert coverage["by_supplies"]["services"] == {
        "vendors": 1, "covered": 0, "cover_bp": 0}  # fmt: skip
    assert coverage["by_supplies"]["cultures"]["cover_bp"] == 10000
    assert report["previous"] == {"audits": 2, "mean_score_bp": 7050,
                                  "mean_delta_bp": 333, "weak_bp": 0,
                                  "weak_delta_bp": 3333}  # fmt: skip
    assert report["gaps"] == {"findings_severity": None, "corrective_actions": None,
                              "audit_cost_cents": None, "duration_minutes": None,
                              "scope": None}  # fmt: skip
    assert "re-audit interval" in report["basis"]["timeliness"]


def test_empty_period_and_invalid_period(seeded: SeedStore) -> None:
    report = vendor_audit_analytics_report(seeded, "2026-09")
    assert (report["audits"], report["weak_bp"]) == (0, None)
    assert report["score_bp"]["mean"] is None
    assert report["vendors"]["biggest_gain"] is None
    assert report["vendors"]["on_time_bp"] is None
    assert report["coverage"]["cover_bp"] is None
    assert report["previous"]["mean_delta_bp"] is None
    with refuses("invalid_period"):
        vendor_audit_analytics_report(seeded, "2026-13")


def test_vendor_audit_analytics_cli(cli_admin: Cli) -> None:
    procurement = cli_admin.group("procurement")
    report = procurement.json("vendor-audit-analytics", "2026-09")
    assert report["audits"] == 0
    assert report["gaps"]["scope"] is None
