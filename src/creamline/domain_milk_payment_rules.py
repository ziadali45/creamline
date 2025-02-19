"""Milk payment validators: run, line, deduction, bonus, advice rules.

Registered hooks for the payment entities; the run builder lives in
domain_milk_payment and reports in domain_milk_payment_reports.
"""

from __future__ import annotations

from creamline.declarations import Record, Value
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival, require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.units import date_of, period_bounds


def _run_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    if values.get("status") == "void":
        return
    rival = first_rival(
        store,
        "milk_payment_run",
        {"period": values.get("period")},
        existing,
        where=lambda row: row["status"] != "void",
    )
    if rival is not None:
        raise conflict(
            "payment_run_already_exists",
            f"run {rival['code']!r} already pays period {values.get('period')}; "
            "void it before rebuilding",
        )


def _line_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    gross = int(values.get("gross_cents") or 0)
    bonus = int(values.get("bonus_cents") or 0)
    deductions = int(values.get("deductions_cents") or 0)
    net = int(values.get("net_cents") or 0)
    if net != gross + bonus - deductions:
        raise ValidationError(
            "payment_line_unreconciled",
            f"net {net} != gross {gross} + bonus {bonus} - deductions {deductions}",
        )
    if net < 0:
        raise ValidationError(
            "payment_line_negative",
            "deductions exceed gross plus bonus; carry the balance as a "
            "deduction next period instead of a negative payment",
        )
    if existing is None:
        run = store.get("milk_payment_run", str(values.get("run")))
        require_status(run, "draft", "payment_run_not_draft", "lines join a draft run only")
        rival = first_rival(
            store,
            "supplier_payment_line",
            {"run": values.get("run"), "supplier": values.get("supplier")},
            where=lambda row: row["status"] != "void",
        )
        if rival is not None:
            raise conflict(
                "payment_line_duplicate",
                f"line {rival['code']!r} already pays {values.get('supplier')} in this run",
            )


def _deduction_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    if int(values.get("amount_cents") or 0) <= 0:
        raise ValidationError("deduction_amount", "a deduction must charge a positive amount")
    if values.get("status") == "waived" and not str(values.get("evidence") or "").strip():
        raise ValidationError(
            "deduction_waiver_evidence",
            "waiving a deduction needs the evidence field to state why",
        )


def _bonus_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    period_bounds(str(values.get("period") or ""))
    delivered = int(values.get("delivered_ml") or 0)
    threshold = int(values.get("threshold_ml") or 0)
    rate = int(values.get("rate_cents_per_litre") or 0)
    earned = int(values.get("earned_cents") or 0)
    expected = (delivered * rate + 500) // 1000 if delivered >= threshold else 0
    if earned != expected:
        raise ValidationError(
            "volume_bonus_unreconciled",
            f"earned {earned} != {expected} for {delivered}ml against a "
            f"{threshold}ml threshold at {rate}c/litre",
        )


def _advice_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    issued = date_of(values.get("issued_on"))
    acknowledged = date_of(values.get("acknowledged_on"))
    if issued and acknowledged and acknowledged < issued:
        raise ValidationError(
            "advice_acknowledged_before_issue",
            f"acknowledged {acknowledged} before the advice was issued {issued}",
        )
    if values.get("status") == "disputed" and not str(values.get("dispute_reason") or "").strip():
        raise ValidationError(
            "advice_dispute_reason", "a disputed advice must state the dispute reason"
        )
    if existing is None:
        line = store.get("supplier_payment_line", str(values.get("line")))
        run = store.get("milk_payment_run", str(line["run"]))
        require_status(
            run,
            ("approved", "paid"),
            "payment_run_not_approved",
            "advices issue only once the run is approved",
        )


def _deduction_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "waived" and not str(record.get("evidence") or "").strip():
        raise ValidationError(
            "deduction_waiver_evidence",
            "waiving a deduction needs the evidence field to state why",
        )


def _advice_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "disputed" and not str(record.get("dispute_reason") or "").strip():
        raise ValidationError(
            "advice_dispute_reason", "a disputed advice must state the dispute reason"
        )


register("milk_payment_run", validate=_run_validate)
register("supplier_payment_line", validate=_line_validate)
register(
    "quality_deduction",
    validate=_deduction_validate,
    before_transition=_deduction_before_transition,
)
register("volume_bonus", validate=_bonus_validate)
register("payment_advice", validate=_advice_validate, before_transition=_advice_before_transition)
