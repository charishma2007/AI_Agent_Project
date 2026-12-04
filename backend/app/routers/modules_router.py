"""Read-only business module endpoints, AI Activity History, Notifications, and UI Preferences."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.auth import get_current_owner
from app.config import get_settings
from app.database import get_db
from app.models import (
    AITaskHistory,
    BusinessOwner,
    BusinessReport,
    BusinessSettings,
    Category,
    Collection,
    ExchangeRecord,
    InventoryTransaction,
    Invoice,
    Notification,
    Order,
    Payment,
    Product,
    ProductVariant,
    PurchaseOrder,
    Quotation,
    ReturnRecord,
    ScheduledTask,
)
from app.services.inventory_service import get_low_stock, get_unsold_stock, search_inventory
from app.services.monitoring_service import (
    generate_business_report,
    generate_recommendations,
    get_business_alerts,
    get_sales_summary,
    run_business_monitoring_scan,
)
from app.services.order_billing_service import find_customer, get_pending_payments, order_to_dict
from app.services.product_service import search_products
from app.services.supplier_return_service import (
    find_supplier,
    get_pending_purchase_orders,
    prepare_restock_plan_data,
)

router = APIRouter(prefix="/api", tags=["Business Modules"])


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _private_file_url(url: Optional[str], owner_id: int) -> Optional[str]:
    if not url:
        return url
    if url.startswith("/pdfs/"):
        filename = Path(url).name
        return f"/api/business-files/{owner_id}/{filename}"
    return url


@router.get("/business-files/{owner_id}/{filename}")
def get_business_file(
    owner_id: int,
    filename: str,
    db: Session = Depends(get_db),
    owner: BusinessOwner = Depends(get_current_owner),
):
    if owner_id != owner.id or Path(filename).name != filename:
        raise HTTPException(status_code=404, detail="Business file not found.")
    settings = get_settings()
    path = settings.pdfs_dir / str(owner.id) / filename
    if not path.is_file():
        first_owner_id = db.query(BusinessOwner.id).order_by(BusinessOwner.id).first()
        if first_owner_id and first_owner_id[0] == owner.id:
            path = settings.pdfs_dir / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Business file not found.")
    return FileResponse(path)


@router.get("/legacy-business-files/{filename}")
def get_legacy_business_file(
    filename: str,
    db: Session = Depends(get_db),
    owner: BusinessOwner = Depends(get_current_owner),
):
    first_owner = db.query(BusinessOwner.id).order_by(BusinessOwner.id).first()
    if not first_owner or owner.id != first_owner[0] or Path(filename).name != filename:
        raise HTTPException(status_code=404, detail="Business file not found.")
    path = get_settings().pdfs_dir / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Business file not found.")
    return FileResponse(path)


@router.get("/dashboard/overview")
def dashboard_overview(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    summary = get_sales_summary(db, period="today")
    insights = generate_recommendations(db)
    alerts = get_business_alerts(db)

    # 7-day sales chart data from real orders
    now = _now()
    chart_series = []
    all_orders = db.query(Order).filter(Order.status != "Cancelled", Order.created_at >= now - timedelta(days=6)).all()
    for offset in range(6, -1, -1):
        day = (now - timedelta(days=offset)).date()
        day_orders = [o for o in all_orders if o.created_at.date() == day]
        chart_series.append({
            "date": day.strftime("%d %b"),
            "retail": round(sum(o.total_amount for o in day_orders if o.order_type == "retail"), 2),
            "wholesale": round(sum(o.total_amount for o in day_orders if o.order_type == "wholesale"), 2),
            "total": round(sum(o.total_amount for o in day_orders), 2),
            "orders": len(day_orders),
        })

    recent_tasks = db.query(AITaskHistory).order_by(AITaskHistory.created_at.desc()).limit(8).all()
    recent_orders = (
        db.query(Order)
        .options(joinedload(Order.customer), joinedload(Order.items), joinedload(Order.invoice))
        .order_by(Order.created_at.desc())
        .limit(5)
        .all()
    )

    return {
        "metrics": summary,
        "sales_chart": chart_series,
        "insights": insights,
        "unread_alert_count": len([a for a in alerts if not a["is_read"]]),
        "active_alert_count": len(alerts),
        "recent_tasks": [
            {
                "id": t.id,
                "task_code": t.task_code,
                "instruction": t.instruction,
                "category": t.category,
                "affected_records": json.loads(t.affected_records_json) if t.affected_records_json else [],
                "execution_status": t.execution_status,
                "approval_status": t.approval_status,
                "result_summary": t.result_summary,
                "is_automatic": t.is_automatic,
                "created_at": t.created_at.isoformat(),
            }
            for t in recent_tasks
        ],
        "recent_orders": [order_to_dict(o) for o in recent_orders],
    }


@router.get("/inventory")
def inventory_module(
    query: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    variants = search_inventory(db, query=query, status=status, category=category)
    transactions = (
        db.query(InventoryTransaction)
        .options(joinedload(InventoryTransaction.variant).joinedload(ProductVariant.product))
        .order_by(InventoryTransaction.created_at.desc())
        .limit(50)
        .all()
    )
    low_items = get_low_stock(db)
    return {
        "variants": variants,
        "summary": {
            "total_variants": len(variants),
            "total_units": sum(v["stock_qty"] for v in variants),
            "low_stock_count": len([v for v in variants if v["status"] == "Low Stock"]),
            "out_of_stock_count": len([v for v in variants if v["status"] == "Out of Stock"]),
        },
        "low_stock_items": low_items,
        "transactions": [
            {
                "id": tx.id,
                "sku": tx.variant.sku if tx.variant else None,
                "product_name": tx.variant.product.name if tx.variant and tx.variant.product else None,
                "size": tx.variant.size if tx.variant else None,
                "color": tx.variant.color if tx.variant else None,
                "change_qty": tx.change_qty,
                "previous_qty": tx.previous_qty,
                "new_qty": tx.new_qty,
                "reason": tx.reason,
                "reference_type": tx.reference_type,
                "reference_id": tx.reference_id,
                "created_at": tx.created_at.isoformat(),
            }
            for tx in transactions
        ],
    }


@router.get("/products")
def products_module(
    query: Optional[str] = None,
    category: Optional[str] = None,
    collection: Optional[str] = None,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    products = search_products(db, query=query, category=category, collection=collection, include_inactive=True)
    categories = db.query(Category).order_by(Category.name).all()
    collections = db.query(Collection).order_by(Collection.name).all()
    return {
        "products": products,
        "categories": [{"id": c.id, "name": c.name, "slug": c.slug} for c in categories],
        "collections": [{"id": c.id, "name": c.name, "season": c.season, "description": c.description} for c in collections],
    }


@router.get("/orders")
def orders_module(
    status: Optional[str] = None,
    order_type: Optional[str] = None,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    q = db.query(Order).options(joinedload(Order.customer), joinedload(Order.items), joinedload(Order.invoice))
    if status:
        q = q.filter(Order.status == status)
    if order_type:
        q = q.filter(Order.order_type == order_type)
    orders = q.order_by(Order.created_at.desc()).all()
    customers = find_customer(db)
    return {
        "orders": [order_to_dict(o) for o in orders],
        "customers": customers,
    }


@router.get("/billing")
def billing_module(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    settings = db.query(BusinessSettings).first()
    quotations = db.query(Quotation).options(joinedload(Quotation.customer), joinedload(Quotation.items)).order_by(Quotation.created_at.desc()).all()
    invoices = db.query(Invoice).options(joinedload(Invoice.customer), joinedload(Invoice.order)).order_by(Invoice.issued_at.desc()).all()
    payments = db.query(Payment).options(joinedload(Payment.customer), joinedload(Payment.order)).order_by(Payment.recorded_at.desc()).all()
    outstanding = get_pending_payments(db)

    total_invoiced = round(sum(i.total_amount for i in invoices), 2)
    total_collected = round(sum(p.amount for p in payments), 2)
    total_outstanding = round(sum(o["balance_due"] for o in outstanding), 2)

    return {
        "pricing_rules": {
            "mode": settings.mode if settings else "retail",
            "currency": settings.currency if settings else "INR",
            "tier1_qty": settings.wholesale_tier1_qty if settings else 25,
            "tier1_discount": settings.wholesale_tier1_discount if settings else 5.0,
            "tier2_qty": settings.wholesale_tier2_qty if settings else 75,
            "tier2_discount": settings.wholesale_tier2_discount if settings else 10.0,
            "default_moq": settings.default_moq if settings else 10,
        },
        "financial_summary": {
            "total_invoiced": total_invoiced,
            "total_collected": total_collected,
            "total_outstanding": total_outstanding,
            "quotation_count": len(quotations),
        },
        "quotations": [
            {
                "id": q.id,
                "quotation_number": q.quotation_number,
                "customer_name": q.customer.business_name or q.customer.name,
                "order_type": q.order_type,
                "status": q.status,
                "subtotal": q.subtotal,
                "discount_percent": q.discount_percent,
                "discount_amount": q.discount_amount,
                "total_amount": q.total_amount,
                "has_stock_warning": q.has_stock_warning,
                "stock_warning_notes": q.stock_warning_notes,
                "pdf_url": _private_file_url(q.pdf_path, _owner.id),
                "created_at": q.created_at.isoformat(),
                "items": [
                    {
                        "product_name": it.product_name,
                        "size": it.size,
                        "color": it.color,
                        "quantity": it.quantity,
                        "unit_price": it.unit_price,
                        "line_total": it.line_total,
                    }
                    for it in q.items
                ],
            }
            for q in quotations
        ],
        "invoices": [
            {
                "id": inv.id,
                "invoice_number": inv.invoice_number,
                "order_number": inv.order.order_number if inv.order else None,
                "customer_name": inv.customer.business_name or inv.customer.name,
                "total_amount": inv.total_amount,
                "paid_amount": inv.paid_amount,
                "balance_due": inv.balance_due,
                "pdf_url": _private_file_url(inv.pdf_path, _owner.id),
                "issued_at": inv.issued_at.isoformat(),
            }
            for inv in invoices
        ],
        "payments": [
            {
                "id": p.id,
                "payment_number": p.payment_number,
                "order_number": p.order.order_number if p.order else None,
                "customer_name": p.customer.business_name or p.customer.name,
                "amount": p.amount,
                "payment_method": p.payment_method,
                "reference_note": p.reference_note,
                "recorded_at": p.recorded_at.isoformat(),
            }
            for p in payments
        ],
        "outstanding_payments": outstanding,
    }


@router.get("/suppliers")
def suppliers_module(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    suppliers = find_supplier(db)
    restock = prepare_restock_plan_data(db)
    pos = (
        db.query(PurchaseOrder)
        .options(joinedload(PurchaseOrder.supplier), joinedload(PurchaseOrder.items))
        .order_by(PurchaseOrder.created_at.desc())
        .all()
    )
    now = _now()
    return {
        "suppliers": suppliers,
        "restock_plan": restock,
        "pending_pos_count": len(get_pending_purchase_orders(db)),
        "purchase_orders": [
            {
                "id": po.id,
                "po_number": po.po_number,
                "supplier_name": po.supplier.name,
                "status": po.status,
                "total_amount": po.total_amount,
                "expected_delivery_date": po.expected_delivery_date.isoformat() if po.expected_delivery_date else None,
                "is_overdue": bool(po.expected_delivery_date and po.expected_delivery_date < now and po.status != "Received"),
                "pdf_url": _private_file_url(po.pdf_path, _owner.id),
                "created_at": po.created_at.isoformat(),
                "items": [
                    {
                        "product_name": it.product_name,
                        "size": it.size,
                        "color": it.color,
                        "sku": it.sku,
                        "ordered_qty": it.ordered_qty,
                        "received_qty": it.received_qty,
                        "unit_cost": it.unit_cost,
                        "line_total": it.line_total,
                    }
                    for it in po.items
                ],
            }
            for po in pos
        ],
    }


@router.get("/returns")
def returns_module(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    returns = (
        db.query(ReturnRecord)
        .options(joinedload(ReturnRecord.order), joinedload(ReturnRecord.customer), joinedload(ReturnRecord.variant).joinedload(ProductVariant.product))
        .order_by(ReturnRecord.created_at.desc())
        .all()
    )
    exchanges = (
        db.query(ExchangeRecord)
        .options(
            joinedload(ExchangeRecord.order),
            joinedload(ExchangeRecord.customer),
            joinedload(ExchangeRecord.original_variant).joinedload(ProductVariant.product),
            joinedload(ExchangeRecord.replacement_variant).joinedload(ProductVariant.product),
        )
        .order_by(ExchangeRecord.created_at.desc())
        .all()
    )
    return {
        "returns": [
            {
                "id": r.id,
                "record_number": r.return_number,
                "type": "Return",
                "order_number": r.order.order_number,
                "customer_name": r.customer.name,
                "original_product": f"{r.variant.product.name} ({r.variant.size}, {r.variant.color})",
                "replacement_product": None,
                "quantity": r.quantity,
                "reason": r.reason,
                "condition": r.condition,
                "price_difference": 0.0,
                "refund_amount": r.refund_amount,
                "refund_status": r.refund_status,
                "status": r.status,
                "pdf_url": _private_file_url(r.receipt_pdf_path, _owner.id),
                "created_at": r.created_at.isoformat(),
            }
            for r in returns
        ],
        "exchanges": [
            {
                "id": e.id,
                "record_number": e.exchange_number,
                "type": "Exchange",
                "order_number": e.order.order_number,
                "customer_name": e.customer.name,
                "original_product": f"{e.original_variant.product.name} ({e.original_variant.size}, {e.original_variant.color})",
                "replacement_product": f"{e.replacement_variant.product.name} ({e.replacement_variant.size}, {e.replacement_variant.color})",
                "quantity": e.quantity,
                "reason": e.reason,
                "condition": e.returned_condition,
                "price_difference": e.price_difference,
                "refund_amount": max(0.0, -e.price_difference),
                "refund_status": "Credit / Adjusted" if e.price_difference != 0 else "Even Exchange",
                "status": e.status,
                "pdf_url": _private_file_url(e.receipt_pdf_path, _owner.id),
                "created_at": e.created_at.isoformat(),
            }
            for e in exchanges
        ],
    }


@router.get("/reports")
def reports_module(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    daily = get_sales_summary(db, "today")
    weekly = get_sales_summary(db, "weekly")
    monthly = get_sales_summary(db, "monthly")
    unsold = get_unsold_stock(db)
    alerts = get_business_alerts(db)
    recommendations = generate_recommendations(db)
    reports = db.query(BusinessReport).order_by(BusinessReport.created_at.desc()).limit(20).all()
    scheduled = db.query(ScheduledTask).all()
    return {
        "summaries": {"today": daily, "weekly": weekly, "monthly": monthly},
        "unsold_inventory": unsold,
        "alerts": alerts,
        "recommendations": recommendations,
        "reports": [
            {
                "id": r.id,
                "report_number": r.report_number,
                "report_type": r.report_type,
                "title": r.title,
                "summary": json.loads(r.summary_json),
                "pdf_url": _private_file_url(r.pdf_path, _owner.id),
                "csv_url": _private_file_url(r.csv_path, _owner.id),
                "generated_by": r.generated_by,
                "created_at": r.created_at.isoformat(),
            }
            for r in reports
        ],
        "scheduled_tasks": [
            {
                "job_name": s.job_name,
                "description": s.description,
                "schedule_cron": s.schedule_cron,
                "last_run_at": s.last_run_at.isoformat() if s.last_run_at else None,
                "last_status": s.last_status,
                "last_summary": s.last_summary,
                "is_enabled": s.is_enabled,
            }
            for s in scheduled
        ],
    }


@router.post("/reports/run-monitoring")
def trigger_monitoring_now(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    return run_business_monitoring_scan(db, record_history=True)


@router.post("/reports/generate-daily")
def trigger_daily_report_now(
    lang: Optional[str] = None,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    res = generate_business_report(db, report_type="DAILY", generated_by="OWNER_COMMAND", lang=lang)
    db.commit()
    return res


@router.post("/documents/{doc_type}/{doc_number}/render")
def render_multilingual_document_pdf(
    doc_type: str,
    doc_number: str,
    lang: str = "en",
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    """Render an invoice, payment receipt, quotation, purchase order, return/exchange receipt, or report PDF in en, te, or hi."""
    from app.pdf_service import (
        generate_business_report_pdf,
        generate_exchange_receipt_pdf,
        generate_invoice_pdf,
        generate_payment_receipt_pdf,
        generate_purchase_order_pdf,
        generate_quotation_pdf,
        generate_return_receipt_pdf,
    )

    norm_lang = lang if lang in ("en", "te", "hi") else "en"
    dtype = doc_type.lower().strip()
    num = doc_number.upper().strip()

    if dtype == "invoice":
        inv = db.query(Invoice).options(joinedload(Invoice.order).joinedload(Order.items), joinedload(Invoice.customer)).filter(Invoice.invoice_number == num).first()
        if not inv:
            raise HTTPException(status_code=404, detail=f"Invoice {num} not found.")
        return {"pdf_url": generate_invoice_pdf(inv, lang=norm_lang), "lang": norm_lang}

    if dtype == "quotation":
        qt = db.query(Quotation).options(joinedload(Quotation.items), joinedload(Quotation.customer)).filter(Quotation.quotation_number == num).first()
        if not qt:
            raise HTTPException(status_code=404, detail=f"Quotation {num} not found.")
        return {"pdf_url": generate_quotation_pdf(qt, lang=norm_lang), "lang": norm_lang}

    if dtype == "payment":
        pay = db.query(Payment).options(joinedload(Payment.order), joinedload(Payment.customer)).filter(Payment.payment_number == num).first()
        if not pay:
            raise HTTPException(status_code=404, detail=f"Payment {num} not found.")
        return {"pdf_url": generate_payment_receipt_pdf(pay, lang=norm_lang), "lang": norm_lang}

    if dtype == "purchase_order":
        po = db.query(PurchaseOrder).options(joinedload(PurchaseOrder.items), joinedload(PurchaseOrder.supplier)).filter(PurchaseOrder.po_number == num).first()
        if not po:
            raise HTTPException(status_code=404, detail=f"Purchase order {num} not found.")
        return {"pdf_url": generate_purchase_order_pdf(po, lang=norm_lang), "lang": norm_lang}

    if dtype == "return":
        ret = db.query(ReturnRecord).options(joinedload(ReturnRecord.order), joinedload(ReturnRecord.customer), joinedload(ReturnRecord.variant).joinedload(ProductVariant.product)).filter(ReturnRecord.return_number == num).first()
        if not ret:
            raise HTTPException(status_code=404, detail=f"Return receipt {num} not found.")
        return {"pdf_url": generate_return_receipt_pdf(ret, lang=norm_lang), "lang": norm_lang}

    if dtype == "exchange":
        exc = db.query(ExchangeRecord).options(
            joinedload(ExchangeRecord.order),
            joinedload(ExchangeRecord.customer),
            joinedload(ExchangeRecord.original_variant).joinedload(ProductVariant.product),
            joinedload(ExchangeRecord.replacement_variant).joinedload(ProductVariant.product),
        ).filter(ExchangeRecord.exchange_number == num).first()
        if not exc:
            raise HTTPException(status_code=404, detail=f"Exchange receipt {num} not found.")
        return {"pdf_url": generate_exchange_receipt_pdf(exc, lang=norm_lang), "lang": norm_lang}

    if dtype == "report":
        rep = db.query(BusinessReport).filter(BusinessReport.report_number == num).first()
        if not rep:
            raise HTTPException(status_code=404, detail=f"Report {num} not found.")
        summary = json.loads(rep.summary_json)
        pdf_data = {
            "generated_at": rep.created_at.strftime("%d %b %Y, %I:%M %p"),
            "generated_by": rep.generated_by,
            "metrics": {
                "total_products": summary.get("total_products", 0),
                "total_available_stock": summary.get("total_available_stock", 0),
                "period_sales": summary.get("period_sales", 0),
                "period_orders": summary.get("period_orders_count", 0),
                "retail_sales": summary.get("retail_sales", 0),
                "wholesale_sales": summary.get("wholesale_sales", 0),
                "estimated_profit": summary.get("estimated_profit", 0),
                "recorded_payments": summary.get("recorded_payments", 0),
                "outstanding_payments": summary.get("outstanding_payments", 0),
                "low_stock_variants": summary.get("low_stock_count", 0),
                "out_of_stock_variants": summary.get("out_of_stock_count", 0),
                "pending_purchase_orders": summary.get("pending_purchase_orders_count", 0),
                "unsold_variants_count": summary.get("unsold_count", 0),
            },
            "recommendations": [r.get("title", "") for r in summary.get("recommendations", []) if isinstance(r, dict)],
        }
        return {"pdf_url": generate_business_report_pdf(rep.report_number, rep.title, pdf_data, lang=norm_lang), "lang": norm_lang}

    raise HTTPException(status_code=400, detail=f"Unsupported document type: {doc_type}")


@router.get("/activity")
def ai_activity_history(
    category: Optional[str] = None,
    execution_status: Optional[str] = None,
    automatic_only: Optional[bool] = None,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    q = db.query(AITaskHistory)
    if category:
        q = q.filter(AITaskHistory.category == category.upper())
    if execution_status:
        q = q.filter(AITaskHistory.execution_status == execution_status)
    if automatic_only is True:
        q = q.filter(AITaskHistory.is_automatic == True)
    rows = q.order_by(AITaskHistory.created_at.desc()).limit(100).all()
    return {
        "tasks": [
            {
                "id": t.id,
                "task_code": t.task_code,
                "instruction": t.instruction,
                "category": t.category,
                "tools_executed": json.loads(t.tools_executed_json) if t.tools_executed_json else [],
                "affected_records": json.loads(t.affected_records_json) if t.affected_records_json else [],
                "before_state": json.loads(t.before_state_json) if t.before_state_json else None,
                "after_state": json.loads(t.after_state_json) if t.after_state_json else None,
                "approval_status": t.approval_status,
                "execution_status": t.execution_status,
                "result_summary": t.result_summary,
                "is_automatic": t.is_automatic,
                "created_at": t.created_at.isoformat(),
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
            for t in rows
        ]
    }


@router.get("/notifications")
def list_notifications(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    return {"notifications": get_business_alerts(db)}


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    notif = db.query(Notification).filter(Notification.id == notif_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"ok": True}


@router.get("/settings")
def get_business_settings(db: Session = Depends(get_db), _owner: BusinessOwner = Depends(get_current_owner)):
    s = db.query(BusinessSettings).first()
    if not s:
        raise HTTPException(status_code=404, detail="Settings not initialized.")
    return {
        "business_name": s.business_name,
        "tagline": s.tagline,
        "mode": s.mode,
        "currency": s.currency,
        "default_low_stock_threshold": s.default_low_stock_threshold,
        "default_target_stock": s.default_target_stock,
        "wholesale_tier1_qty": s.wholesale_tier1_qty,
        "wholesale_tier1_discount": s.wholesale_tier1_discount,
        "wholesale_tier2_qty": s.wholesale_tier2_qty,
        "wholesale_tier2_discount": s.wholesale_tier2_discount,
        "default_moq": s.default_moq,
        "return_window_days": s.return_window_days,
        "exchange_window_days": s.exchange_window_days,
        "unsold_days_threshold": s.unsold_days_threshold,
        "daily_report_hour": s.daily_report_hour,
        "daily_report_minute": s.daily_report_minute,
        "language": s.language,
        "theme": s.theme,
        "notifications_enabled": s.notifications_enabled,
    }


class UIPreferenceUpdate(BaseModel):
    mode: Optional[str] = None
    theme: Optional[str] = None
    language: Optional[str] = None
    notifications_enabled: Optional[bool] = None


@router.patch("/settings/preferences")
def update_ui_preferences(
    body: UIPreferenceUpdate,
    db: Session = Depends(get_db),
    _owner: BusinessOwner = Depends(get_current_owner),
):
    """Updates ONLY UI/view preferences (mode, theme, language, notification toggle). Business rules require AI Agent."""
    s = db.query(BusinessSettings).first()
    if not s:
        raise HTTPException(status_code=404, detail="Settings not initialized.")
    if body.mode in {"retail", "wholesale"}:
        s.mode = body.mode
    if body.theme in {"light", "dark"}:
        s.theme = body.theme
    if body.language in {"en", "te", "hi", "tenglish"}:
        s.language = body.language
    if body.notifications_enabled is not None:
        s.notifications_enabled = body.notifications_enabled
    s.updated_at = _now()
    db.commit()
    return {
        "mode": s.mode,
        "theme": s.theme,
        "language": s.language,
        "notifications_enabled": s.notifications_enabled,
    }
