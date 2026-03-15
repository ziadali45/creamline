"""Procurement commands: summary and order total."""

from __future__ import annotations

from creamline.commands_rows import area_commands
from creamline.domain_agreement_reports import (
    agreement_register,
    tender_report,
    vendor_audit_report,
)
from creamline.domain_procurement import order_total_cents, procurement_summary
from creamline.domain_procurement_analytics import supplier_scorecard_report
from creamline.domain_procurement_cycle import procurement_cycle_report
from creamline.domain_procurement_depth import (
    claims_report,
    requisition_pipeline,
    stock_variance,
)
from creamline.domain_procurement_reports import contract_prices, vendor_performance
from creamline.domain_vendor_audit_analytics import vendor_audit_analytics_report

procurement = area_commands("procurement")


procurement.summary(
    "vendors, orders, overdue deliveries, open order value", procurement_summary, dated=True
)


procurement.code(
    "order-total",
    "line totals and exact order value for one purchase order",
    "order",
    order_total_cents,
    help="purchase order code",
)


procurement.on("requisitions", "open requisitions, overdue and stale named", requisition_pipeline)
procurement.period("claims", "supplier claims claimed versus recovered", claims_report)
procurement.period(
    "procurement-cycle",
    "requisition to order to receipt to claim flow",
    procurement_cycle_report,
)
procurement.period("stock-variance", "count variance valued at cost", stock_variance)
procurement.period(
    "vendor-performance", "spend, on-time receipts, claims by vendor", vendor_performance
)
procurement.on("contract-prices", "active contract prices expiring soon", contract_prices)

procurement.on("agreements", "active agreements, spend, rebate, expiry", agreement_register)
procurement.period("tenders", "tender bids, spread, winning margin", tender_report)
procurement.on("vendor-audits", "latest vendor audit, weak and overdue", vendor_audit_report)
procurement.period(
    "supplier-scorecard",
    "OTIF, lead time, price variance, concentration by vendor",
    supplier_scorecard_report,
)

procurement.period(
    "vendor-audit-analytics",
    "audit scores, movement, re-audit timeliness and cover for a period",
    vendor_audit_analytics_report,
)
