"""Finance commands: summary and unmatched bank lines."""

from datetime import date

from creamline.commands import (
    ON_ARG,
    Arg,
    Context,
    code_arg,
    date_value,
    read_command,
    write_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_ageing_reports import (
    ageing_report,
    collections_report,
    credit_holds_report,
    snapshot_history,
)
from creamline.domain_collection_analytics import (
    ageing_migration_report,
    dunning_effectiveness_report,
)
from creamline.domain_finance import finance_summary, unmatched_bank, vat_net_cents
from creamline.domain_finance_ageing import build_ageing_snapshot
from creamline.domain_finance_close import close_checklist, journal_register, trial_balance
from creamline.domain_finance_integrity import finance_integrity_report
from creamline.domain_journal_analytics import journal_analytics_report
from creamline.domain_payment_plans import (
    create_payment_plan,
    pay_instalment,
    plan_position,
)
from creamline.domain_reconciliation_analytics import reconciliation_analytics_report
from creamline.domain_recovery_flow import recovery_flow_report
from creamline.summaries import pick

finance = area_commands("finance")


finance.summary("credits issued, VAT net filed, unmatched bank lines", finance_summary, dated=True)


@read_command("finance", "unmatched-bank", "bank statement lines not yet matched to a payment")
def unmatched(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    rows = unmatched_bank(ctx.store)
    return {
        "lines": rows,
        "count": len(rows),
        "total_cents": sum(int(str(row["amount_cents"])) for row in rows),
    }


@read_command(
    "finance", "vat-position", "net VAT per filed return: positive payable, negative reclaim"
)
def vat_position(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    rows = [
        {
            **pick(row, "code", "period", "output_tax_cents", "input_tax_cents"),
            "net_cents": vat_net_cents(row),
        }
        for row in ctx.store.all_records("vat_return", filters={"status": "filed"})
    ]
    rows.sort(key=lambda row: str(row["period"]))
    return {
        "returns": rows,
        "count": len(rows),
        "net_cents": sum(int(str(row["net_cents"])) for row in rows),
    }


@write_command(
    "finance",
    "create-plan",
    "split one open invoice's outstanding balance into instalments",
    args=(
        code_arg("plan", "new payment plan code"),
        Arg("invoice", required=True, help="invoice code"),
        Arg("instalments", required=True, kind="int", help="number of instalments"),
        Arg("first-due", required=True, kind="date", help="first due date YYYY-MM-DD"),
        Arg("interval-days", kind="int", default=30, help="days between instalments"),
    ),
)
def create_plan(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return create_payment_plan(
        ctx.store,
        str(args["plan"]),
        str(args["invoice"]),
        int(str(args["instalments"])),
        date_value(args, "first-due"),
        int(str(args["interval-days"] or 30)),
        ctx.actor.name,
    )


@write_command(
    "finance",
    "pay-instalment",
    "pay toward one instalment, recording a real invoice payment",
    args=(
        code_arg("instalment"),
        Arg("amount-cents", required=True, kind="int", help="payment in cents"),
        ON_ARG,
    ),
)
def pay(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return pay_instalment(
        ctx.store,
        str(args["instalment"]),
        int(str(args["amount-cents"])),
        date_value(args),
        ctx.actor.name,
    )


@read_command(
    "finance",
    "plan-position",
    "instalment schedule, paid total, and overdue instalments",
    args=(code_arg("plan", "payment plan code"),),
)
def position(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return plan_position(ctx.store, str(args["plan"]), date.today())


finance.period("trial-balance", "posted journal totals by account", trial_balance)
finance.period("close-checklist", "what still blocks the period close", close_checklist)
finance.period("journal-register", "journals in a period with balance state", journal_register)
finance.period(
    "journal-analytics",
    "journal cohort, posted concentration, accounts, backlog",
    journal_analytics_report,
)
finance.period(
    "reconciliation-analytics",
    "reconciliation proof, bank matching, VAT, close lag",
    reconciliation_analytics_report,
)


finance.dated("ageing", "receivables buckets overall and per customer", ageing_report)
finance.period("collections", "dunning, promises, write-off pipeline", collections_report)
finance.dated("credit-holds", "active holds and overdue blocking release", credit_holds_report)
finance.period("ageing-history", "ageing snapshots struck in the period", snapshot_history)


@write_command(
    "finance",
    "build-ageing-snapshot",
    "strike and record the receivables ageing snapshot for a date",
    args=(ON_ARG,),
)
def build_snapshot(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return build_ageing_snapshot(ctx.store, date_value(args), ctx.actor.name)


finance.period(
    "ageing-migration", "bucket migration matrix with roll and cure rates", ageing_migration_report
)
finance.period(
    "dunning-effectiveness",
    "notice conversion, promises, plans, holds, DSO",
    dunning_effectiveness_report,
)

finance.period(
    "recovery-flow",
    "invoice, payment, escalation, and write-off flow",
    recovery_flow_report,
)


finance.period(
    "finance-integrity",
    "finance integrity: credit notes, payment plans, instalments, journals, and dunning agreed",
    finance_integrity_report,
)
