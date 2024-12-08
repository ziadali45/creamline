"""Procurement commands: summary and order total."""

from __future__ import annotations

from creamline.commands_rows import code_command, on_command, period_command, summary_command
from creamline.domain_procurement import order_total_cents, procurement_summary
from creamline.domain_procurement_depth import (
    claims_report,
    requisition_pipeline,
    stock_variance,
)
from creamline.domain_procurement_reports import contract_prices, vendor_performance

summary_command(
    "procurement",
    "vendors, orders, overdue deliveries, open order value",
    procurement_summary,
    dated=True,
)


code_command(
    "procurement",
    "order-total",
    "line totals and exact order value for one purchase order",
    "order",
    order_total_cents,
    help="purchase order code",
)


on_command(
    "procurement",
    "requisitions",
    "open requisitions, overdue and stale named",
    requisition_pipeline,
)
period_command("procurement", "claims", "supplier claims claimed versus recovered", claims_report)
period_command("procurement", "stock-variance", "count variance valued at cost", stock_variance)
period_command(
    "procurement",
    "vendor-performance",
    "spend, on-time receipts, claims by vendor",
    vendor_performance,
)
on_command(
    "procurement", "contract-prices", "active contract prices expiring soon", contract_prices
)
