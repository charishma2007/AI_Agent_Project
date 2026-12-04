"""Proactive Business Monitoring, Alerts, Analytics, and Report Generation services."""

import csv
from datetime import datetime, timedelta, timezone
import json
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.database import current_tenant_owner_id
from app.models import (
    AITaskHistory,
    BusinessReport,
    BusinessSettings,
    ExchangeRecord,
    Notification,
    Order,
    OrderItem,
    Payment,
    Product,
    ProductVariant,
    PurchaseOrder,
    ReturnRecord,
    ScheduledTask,
)
from app.pdf_service import generate_business_report_pdf, tenant_file_path, tenant_file_url
from app.services.inventory_service import get_low_stock, get_unsold_stock
from app.services.order_billing_service import _next_sequence, get_pending_orders, get_pending_payments
from app.services.supplier_return_service import get_pending_purchase_orders


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _scheduled_task(db: Session, job_name: str) -> Optional[ScheduledTask]:
    owner_id = current_tenant_owner_id()
    names = [job_name]
    if owner_id and owner_id != 1:
        names.insert(0, f"{job_name}:{owner_id}")
    return db.query(ScheduledTask).filter(ScheduledTask.job_name.in_(names)).first()


def _upsert_alert(
    db: Session,
    alert_key: str,
    category: str,
    severity: str,
    title: str,
    message: str,
    action_label: Optional[str] = None,
    action_prompt: Optional[str] = None,
) -> Notification:
    owner_id = current_tenant_owner_id()
    if owner_id and owner_id != 1:
        alert_key = f"owner:{owner_id}:{alert_key}"
    existing = db.query(Notification).filter(Notification.alert_key == alert_key).first()
    now = _now()
    if existing:
        existing.category = category
        existing.severity = severity
        existing.title = title
        existing.message = message
        existing.suggested_action_label = action_label
        existing.suggested_action_prompt = action_prompt
        existing.is_resolved = False
        existing.updated_at = now
        return existing

    notif = Notification(
        alert_key=alert_key,
        category=category,
        severity=severity,
        title=title,
        message=message,
        suggested_action_label=action_label,
        suggested_action_prompt=action_prompt,
        is_read=False,
        is_resolved=False,
        created_at=now,
        updated_at=now,
    )
    db.add(notif)
    return notif


def run_business_monitoring_scan(db: Session, record_history: bool = True) -> Dict[str, Any]:
    """Scan inventory, orders, payments, suppliers, and unsold stock; update deduplicated alerts."""
    now = _now()
    active_keys = set()

    # 1. Low & Out-of-Stock Variants
    low_items = get_low_stock(db)
    for item in low_items:
        vid = item["variant_id"]
        rec_qty = item["recommended_restock_qty"]
        if item["stock_qty"] == 0:
            key = f"out_of_stock:{vid}"
            active_keys.add(key)
            _upsert_alert(
                db,
                key,
                "INVENTORY",
                "critical",
                f"Out of Stock: {item['product_name']} ({item['size']}, {item['color']})",
                f"{item['product_name']} ({item['size']}, {item['color']}) has 0 units available. Recommended restocking quantity: {rec_qty} units.",
                "Prepare Restock Plan",
                f"Prepare a restock plan and purchase order for {item['product_name']} size {item['size']} ({rec_qty} units).",
            )
        else:
            key = f"low_stock:{vid}"
            active_keys.add(key)
            _upsert_alert(
                db,
                key,
                "INVENTORY",
                "warning",
                f"Low Stock: {item['product_name']} ({item['size']})",
                f"{item['size']} {item['product_name']} ({item['color']}) has only {item['stock_qty']} units remaining. Recommended restocking quantity: {rec_qty} units.",
                "Prepare Restock Plan",
                "Prepare a restock plan for all low-stock clothing products.",
            )

    # 2. Overdue Supplier Purchase Orders
    pending_pos = get_pending_purchase_orders(db)
    overdue_pos = [p for p in pending_pos if p["is_overdue"]]
    for po in overdue_pos:
        key = f"overdue_po:{po['id']}"
        active_keys.add(key)
        _upsert_alert(
            db,
            key,
            "SUPPLIER",
            "critical",
            f"Overdue Delivery: {po['po_number']} ({po['supplier_name']})",
            f"Purchase order {po['po_number']} from {po['supplier_name']} (Rs. {po['total_amount']:,.2f}) is past its expected delivery date.",
            "Review Pending POs",
            f"Check details and status of overdue purchase order {po['po_number']}.",
        )

    # 3. Outstanding / Overdue Customer Payments
    pending_pays = get_pending_payments(db)
    for pay in pending_pays:
        key = f"payment_due:{pay['order_id']}"
        active_keys.add(key)
        sev = "critical" if pay["is_overdue"] else "warning"
        label = "Overdue Payment" if pay["is_overdue"] else "Pending Payment"
        _upsert_alert(
            db,
            key,
            "PAYMENT",
            sev,
            f"{label}: {pay['order_number']} ({pay['customer_name']})",
            f"{pay['customer_name']} has Rs. {pay['balance_due']:,.2f} outstanding on {pay['order_number']}.",
            "Check Pending Payments",
            "List all pending and overdue customer payments with contact numbers.",
        )

    # 4. Pending Orders Summary
    pending_orders = [o for o in get_pending_orders(db) if o["status"] in {"Pending", "Processing"}]
    if pending_orders:
        key = "pending_orders:summary"
        active_keys.add(key)
        _upsert_alert(
            db,
            key,
            "ORDER",
            "info",
            f"{len(pending_orders)} Orders Require Attention",
            f"{len(pending_orders)} orders are currently in Pending or Processing state.",
            "Review Pending Orders",
            "Review all pending and processing orders and summarize what needs fulfillment.",
        )

    # 5. Unsold Stock Summary
    unsold = get_unsold_stock(db)
    if unsold["count"] > 0:
        key = "unsold_stock:summary"
        active_keys.add(key)
        _upsert_alert(
            db,
            key,
            "UNSOLD",
            "warning",
            f"{unsold['count']} Variants Unsold > {unsold['threshold_days']} Days",
            f"{unsold['count']} clothing variants have remained unsold for more than {unsold['threshold_days']} days. Clearance recommendations are ready.",
            "Analyze Unsold Inventory",
            "Analyze unsold inventory and recommend clearance discounts.",
        )

    # Resolve alerts that are no longer active
    unresolved = db.query(Notification).filter(Notification.is_resolved == False).all()
    for n in unresolved:
        if n.alert_key not in active_keys and n.category != "REPORT":
            n.is_resolved = True
            n.updated_at = now

    summary = (
        f"Scan complete: {len(low_items)} low/out-of-stock variants, "
        f"{len(overdue_pos)} overdue POs, {len(pending_pays)} pending payments, "
        f"{unsold['count']} unsold variants."
    )

    sched = _scheduled_task(db, "business_monitoring_scan")
    if sched:
        sched.last_run_at = now
        sched.last_status = "Completed"
        sched.last_summary = summary

    if record_history:
        task_code = _next_sequence(db, AITaskHistory, AITaskHistory.task_code, "TSK-", 1001)
        db.add(AITaskHistory(
            task_code=task_code,
            instruction="Automatic Scheduled Business Monitoring Scan",
            category="MONITORING",
            tools_executed_json=json.dumps(["get_low_stock", "get_pending_purchase_orders", "get_pending_payments", "get_unsold_stock"]),
            affected_records_json=json.dumps([f"{len(active_keys)} active operational alerts"]),
            approval_status="NOT_REQUIRED",
            execution_status="Completed",
            result_summary=summary,
            is_automatic=True,
            created_at=now,
            completed_at=now,
        ))

    db.commit()
    return {
        "scanned_at": now.isoformat(),
        "low_stock_count": len(low_items),
        "overdue_po_count": len(overdue_pos),
        "pending_payments_count": len(pending_pays),
        "unsold_count": unsold["count"],
        "active_alert_count": len(active_keys),
        "summary": summary,
    }


def get_business_alerts(db: Session, include_resolved: bool = False) -> List[Dict[str, Any]]:
    q = db.query(Notification)
    if not include_resolved:
        q = q.filter(Notification.is_resolved == False)
    alerts = q.order_by(Notification.created_at.desc()).all()
    return [
        {
            "id": a.id,
            "alert_key": a.alert_key,
            "category": a.category,
            "severity": a.severity,
            "title": a.title,
            "message": a.message,
            "suggested_action_label": a.suggested_action_label,
            "suggested_action_prompt": a.suggested_action_prompt,
            "is_read": a.is_read,
            "is_resolved": a.is_resolved,
            "created_at": a.created_at.isoformat(),
        }
        for a in alerts
    ]


def get_sales_summary(db: Session, period: Optional[str] = "today") -> Dict[str, Any]:
    now = _now()
    p = (period or "today").lower()
    if p == "weekly":
        since = now - timedelta(days=7)
    elif p == "monthly":
        since = now - timedelta(days=30)
    else:
        since = now.replace(hour=0, minute=0, second=0, microsecond=0)

    orders = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.status != "Cancelled", Order.created_at >= since)
        .all()
    )
    all_active_orders = db.query(Order).filter(Order.status != "Cancelled").all()

    period_sales = round(sum(o.total_amount for o in orders), 2)
    retail_sales = round(sum(o.total_amount for o in orders if o.order_type == "retail"), 2)
    wholesale_sales = round(sum(o.total_amount for o in orders if o.order_type == "wholesale"), 2)
    period_cost = round(sum(it.unit_cost * it.quantity for o in orders for it in o.items), 2)
    period_profit = round(period_sales - period_cost, 2)

    payments = db.query(Payment).filter(Payment.recorded_at >= since).all()
    recorded_payments = round(sum(pay.amount for pay in payments), 2)
    outstanding_total = round(sum(max(0.0, o.total_amount - o.paid_amount) for o in all_active_orders), 2)

    low_items = get_low_stock(db)
    out_of_stock = [i for i in low_items if i["stock_qty"] == 0]
    pending_orders = get_pending_orders(db)
    pending_pos = get_pending_purchase_orders(db)
    returns_count = db.query(ReturnRecord).filter(ReturnRecord.created_at >= since).count()
    exchanges_count = db.query(ExchangeRecord).filter(ExchangeRecord.created_at >= since).count()

    # Best-selling products across all active orders
    item_sales = (
        db.query(OrderItem.product_name, func.sum(OrderItem.quantity).label("qty"), func.sum(OrderItem.line_total).label("rev"))
        .join(Order)
        .filter(Order.status != "Cancelled")
        .group_by(OrderItem.product_name)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(5)
        .all()
    )
    best_sellers = [{"product_name": r[0], "units_sold": int(r[1]), "revenue": round(float(r[2]), 2)} for r in item_sales]

    total_products = db.query(Product).filter(Product.is_active == True).count()
    total_stock = db.query(func.coalesce(func.sum(ProductVariant.stock_qty), 0)).scalar() or 0

    return {
        "period": p,
        "since": since.isoformat(),
        "total_products": total_products,
        "total_available_stock": int(total_stock),
        "period_sales": period_sales,
        "period_orders_count": len(orders),
        "completed_orders_count": len([o for o in orders if o.status == "Completed"]),
        "retail_sales": retail_sales,
        "wholesale_sales": wholesale_sales,
        "estimated_profit": period_profit,
        "recorded_payments": recorded_payments,
        "outstanding_payments": outstanding_total,
        "low_stock_count": len(low_items),
        "out_of_stock_count": len(out_of_stock),
        "pending_orders_count": len(pending_orders),
        "pending_purchase_orders_count": len(pending_pos),
        "returns_count": returns_count,
        "exchanges_count": exchanges_count,
        "best_sellers": best_sellers,
    }


def generate_recommendations(db: Session) -> List[Dict[str, str]]:
    recs = []
    low = get_low_stock(db)
    if low:
        recs.append({
            "category": "INVENTORY",
            "title": f"{len(low)} product variants require restocking.",
            "action_label": "Prepare Restock Plan",
            "action_prompt": "Prepare a restock plan for all low-stock clothing products.",
        })
    unsold = get_unsold_stock(db)
    if unsold["count"] > 0:
        recs.append({
            "category": "UNSOLD",
            "title": f"{unsold['count']} products have remained unsold for more than {unsold['threshold_days']} days.",
            "action_label": "Analyze Unsold Inventory",
            "action_prompt": "Analyze unsold inventory and suggest clearance discounts.",
        })
    overdue_pos = [p for p in get_pending_purchase_orders(db) if p["is_overdue"]]
    if overdue_pos:
        recs.append({
            "category": "SUPPLIER",
            "title": f"{len(overdue_pos)} supplier purchase order(s) are overdue.",
            "action_label": "Review Overdue POs",
            "action_prompt": "List all overdue supplier purchase orders and suggest follow-up.",
        })
    pays = get_pending_payments(db)
    if pays:
        recs.append({
            "category": "PAYMENT",
            "title": f"{len(pays)} customer payments are pending.",
            "action_label": "Check Pending Payments",
            "action_prompt": "Check all outstanding customer payments and summarize balances.",
        })
    return recs


def generate_business_report(
    db: Session,
    report_type: Optional[str] = "DAILY",
    generated_by: str = "OWNER_COMMAND",
    lang: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate a real persisted business report with PDF and CSV files."""
    rt = (report_type or "DAILY").upper()
    period_map = {"DAILY": "today", "WEEKLY": "weekly", "MONTHLY": "monthly"}
    summary = get_sales_summary(db, period=period_map.get(rt, "today"))
    recs = generate_recommendations(db)
    unsold = get_unsold_stock(db)

    if not lang:
        biz = db.query(BusinessSettings).first()
        lang = biz.language if biz and biz.language in ("en", "te", "hi") else "en"

    now = _now()
    rep_num = _next_sequence(db, BusinessReport, BusinessReport.report_number, "RPT-", 1001)
    title = f"RK Fashion World — {rt.title()} Business Report ({now.strftime('%d %b %Y')})"

    metrics_payload = {
        "total_products": summary["total_products"],
        "total_available_stock": summary["total_available_stock"],
        "period_sales": summary["period_sales"],
        "period_orders": summary["period_orders_count"],
        "completed_orders": summary["completed_orders_count"],
        "retail_sales": summary["retail_sales"],
        "wholesale_sales": summary["wholesale_sales"],
        "estimated_profit": summary["estimated_profit"],
        "recorded_payments": summary["recorded_payments"],
        "outstanding_payments": summary["outstanding_payments"],
        "low_stock_variants": summary["low_stock_count"],
        "out_of_stock_variants": summary["out_of_stock_count"],
        "pending_purchase_orders": summary["pending_purchase_orders_count"],
        "unsold_variants_count": unsold["count"],
        "returns_count": summary["returns_count"],
        "exchanges_count": summary["exchanges_count"],
    }
    pdf_data = {
        "generated_at": now.strftime("%d %b %Y, %I:%M %p"),
        "generated_by": generated_by,
        "metrics": metrics_payload,
        "recommendations": [r["title"] for r in recs],
    }
    pdf_url = generate_business_report_pdf(rep_num, title, pdf_data, lang=lang)

    # Also write CSV export
    csv_filename = f"{rep_num}.csv"
    csv_path = tenant_file_path(csv_filename)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Metric", "Value"])
        for k, v in metrics_payload.items():
            writer.writerow([k, v])
    csv_url = tenant_file_url(csv_filename)

    full_summary = {
        **summary,
        "recommendations": recs,
        "unsold_count": unsold["count"],
    }
    report = BusinessReport(
        report_number=rep_num,
        report_type=rt,
        title=title,
        summary_json=json.dumps(full_summary),
        pdf_path=pdf_url,
        csv_path=csv_url,
        generated_by=generated_by,
        created_at=now,
    )
    db.add(report)

    if generated_by == "AUTOMATIC":
        _upsert_alert(
            db,
            f"daily_report:{now.strftime('%Y-%m-%d')}",
            "REPORT",
            "info",
            f"Daily Business Report Ready ({rep_num})",
            f"Today's sales: Rs. {summary['period_sales']:,.2f} across {summary['period_orders_count']} orders. Outstanding payments: Rs. {summary['outstanding_payments']:,.2f}.",
            "View Report",
            "Show me today's generated business report summary.",
        )
        sched = _scheduled_task(db, "daily_business_report")
        if sched:
            sched.last_run_at = now
            sched.last_status = "Completed"
            sched.last_summary = f"Generated {rep_num} (Sales Rs. {summary['period_sales']:,.2f})"

        task_code = _next_sequence(db, AITaskHistory, AITaskHistory.task_code, "TSK-", 1001)
        db.add(AITaskHistory(
            task_code=task_code,
            instruction=f"Automatic Scheduled {rt.title()} Business Report",
            category="REPORT",
            tools_executed_json=json.dumps(["get_sales_summary", "generate_business_report"]),
            affected_records_json=json.dumps([rep_num]),
            approval_status="NOT_REQUIRED",
            execution_status="Completed",
            result_summary=f"Generated {rep_num}: Sales Rs. {summary['period_sales']:,.2f}, Orders {summary['period_orders_count']}.",
            is_automatic=True,
            created_at=now,
            completed_at=now,
        ))

    db.flush()
    return {
        "report_number": rep_num,
        "report_type": rt,
        "title": title,
        "summary": full_summary,
        "pdf_url": pdf_url,
        "csv_url": csv_url,
        "generated_by": generated_by,
        "created_at": now.isoformat(),
    }


def analyze_unsold_inventory(db: Session, days: Optional[int] = None) -> Dict[str, Any]:
    return get_unsold_stock(db, days=days)
