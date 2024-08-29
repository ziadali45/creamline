"""Finance commands: summary and unmatched bank lines."""

from creamline.commands import Context, read_command, summary_command
from creamline.declarations import Value
from creamline.domain_finance import finance_summary, unmatched_bank, vat_net_cents

summary_command(
    "finance",
    "credits issued, VAT net filed, unmatched bank lines",
    finance_summary,
    dated=True,
)


@read_command(
    "finance",
    "unmatched-bank",
    "bank statement lines not yet matched to a payment",
)
def unmatched(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    rows = unmatched_bank(ctx.store)
    return {
        "lines": rows,
        "count": len(rows),
        "total_cents": sum(int(str(row["amount_cents"])) for row in rows),
    }


@read_command(
    "finance",
    "vat-position",
    "net VAT per filed return: positive payable, negative reclaim",
)
def vat_position(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    rows = [
        {
            "code": row["code"],
            "period": row["period"],
            "output_tax_cents": row["output_tax_cents"],
            "input_tax_cents": row["input_tax_cents"],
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
