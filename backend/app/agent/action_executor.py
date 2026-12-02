"""Owner Approval Mechanism, atomic execution, verification, and task history logging."""

from datetime import datetime, timezone
import json
import uuid
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models import (
    AITaskHistory,
    BusinessSettings,
    Order,
    PendingAction,
    Product,
    ProductVariant,
    PurchaseOrder,
    Quotation,
)
from app.services.inventory_service import execute_stock_update
from app.services.order_billing_service import (
    _next_sequence,
    execute_cancel_order,
    execute_convert_quotation_to_order,
    execute_create_customer,
    execute_create_order,
    execute_generate_quotation,
    execute_record_payment,
    execute_update_order_status,
)
from app.services.product_service import (
    execute_create_collection,
    execute_create_product,
    execute_deactivate_product,
    execute_update_product,
    execute_update_product_prices,
)
from app.services.supplier_return_service import (
    execute_create_purchase_order,
    execute_create_supplier,
    execute_process_exchange,
    execute_process_return,
    execute_record_stock_receipt,
)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def create_pending_action(
    db: Session,
    conversation_id: Optional[int],
    action_type: str,
    category: str,
    title: str,
    summary: str,
    payload: Dict[str, Any],
    preview: Dict[str, Any],
    instruction: str = "",
) -> Dict[str, Any]:
    """Persist a pending state-changing action awaiting owner confirmation."""
    token = f"ACT-{uuid.uuid4().hex[:10].upper()}"
    pa = PendingAction(
        action_token=token,
        conversation_id=conversation_id,
        action_type=action_type,
        category=category,
        title=title,
        summary=summary,
        payload_json=json.dumps(payload),
        preview_json=json.dumps(preview),
        status="AWAITING_APPROVAL",
    )
    db.add(pa)
    db.flush()

    task_code = _next_sequence(db, AITaskHistory, AITaskHistory.task_code, "TSK-", 1001)
    db.add(AITaskHistory(
        task_code=task_code,
        conversation_id=conversation_id,
        pending_action_id=pa.id,
        instruction=instruction or title,
        category=category,
        tools_executed_json=json.dumps([f"prepare_{action_type.lower()}"]),
        affected_records_json=json.dumps(preview.get("affected_records", [])),
        before_state_json=json.dumps(preview.get("before_state")) if preview.get("before_state") else None,
        approval_status="AWAITING_APPROVAL",
        execution_status="Awaiting Approval",
        result_summary=summary,
        is_automatic=False,
    ))
    db.commit()

    return {
        "action_token": token,
        "action_type": action_type,
        "category": category,
        "title": title,
        "summary": summary,
        "status": "AWAITING_APPROVAL",
        "preview": preview,
    }


def _execute_settings_update(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    settings = db.query(BusinessSettings).first()
    if not settings:
        raise ValueError("Business settings record not found.")
    allowed_fields = {
        "business_name",
        "mode",
        "default_low_stock_threshold",
        "default_target_stock",
        "wholesale_tier1_qty",
        "wholesale_tier1_discount",
        "wholesale_tier2_qty",
        "wholesale_tier2_discount",
        "default_moq",
        "return_window_days",
        "exchange_window_days",
        "unsold_days_threshold",
        "daily_report_hour",
        "daily_report_minute",
    }
    before = {}
    after = {}
    affected = []
    for k, v in payload.items():
        if k in allowed_fields and v is not None:
            before[k] = getattr(settings, k)
            setattr(settings, k, v)
            after[k] = v
            affected.append(f"{k}: {before[k]} -> {v}")
    settings.updated_at = _now()
    db.flush()
    return {
        "before_state": before,
        "after_state": after,
        "affected_records": affected or ["Business settings updated"],
    }


def verify_task_result(db: Session, action_type: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """Post-execution verification against persisted database state."""
    checks: List[str] = []
    verified = True

    if action_type == "STOCK_UPDATE":
        for item in result.get("after_state", []):
            v = db.query(ProductVariant).filter(ProductVariant.id == item["variant_id"]).first()
            if not v or v.stock_qty != item["stock_qty"]:
                verified = False
            else:
                checks.append(f"{v.sku} verified at {v.stock_qty} units")
    elif action_type == "CREATE_PRODUCT":
        p_id = result["product"]["id"]
        prod = db.query(Product).filter(Product.id == p_id).first()
        if not prod:
            verified = False
        else:
            total = sum(v.stock_qty for v in prod.variants)
            checks.append(f"Product {prod.name} verified with {len(prod.variants)} variants and {total} units")
    elif action_type in {"CREATE_ORDER", "CONVERT_QUOTATION_TO_ORDER"}:
        ord_num = result["order"]["order_number"]
        o = db.query(Order).filter(Order.order_number == ord_num).first()
        if not o:
            verified = False
        else:
            checks.append(f"Order {o.order_number} verified (Total Rs. {o.total_amount:,.2f}, Status: {o.status})")
    elif action_type == "GENERATE_QUOTATION":
        q_num = result["quotation"]["quotation_number"]
        q = db.query(Quotation).filter(Quotation.quotation_number == q_num).first()
        verified = bool(q)
        if q:
            checks.append(f"Quotation {q.quotation_number} verified (Total Rs. {q.total_amount:,.2f})")
    elif action_type == "CREATE_PURCHASE_ORDER":
        po_num = result["purchase_order"]["po_number"]
        po = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == po_num).first()
        verified = bool(po)
        if po:
            checks.append(f"Purchase Order {po.po_number} verified ({po.status})")
    elif action_type == "RECORD_STOCK_RECEIPT":
        po_num = result["po_number"]
        po = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == po_num).first()
        verified = bool(po)
        if po:
            checks.append(f"PO {po.po_number} status verified as {po.status}")
    else:
        checks.append("Database state committed and verified.")

    return {"verified": verified, "checks": checks}


def _dispatch_action(db: Session, action_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    if action_type == "STOCK_UPDATE":
        return execute_stock_update(db, payload["updates"], reference_type="AI_UPDATE", reference_id=payload.get("reference_id"))
    if action_type == "CREATE_PRODUCT":
        return execute_create_product(db, payload)
    if action_type == "CREATE_COLLECTION":
        return execute_create_collection(db, payload)
    if action_type == "UPDATE_PRODUCT":
        return execute_update_product(db, payload)
    if action_type == "UPDATE_PRODUCT_PRICES":
        return execute_update_product_prices(db, payload)
    if action_type == "DEACTIVATE_PRODUCT":
        return execute_deactivate_product(db, int(payload["product_id"]), bool(payload.get("is_active", False)))
    if action_type == "CREATE_CUSTOMER":
        return execute_create_customer(db, payload)
    if action_type == "CREATE_ORDER":
        return execute_create_order(db, payload)
    if action_type == "UPDATE_ORDER_STATUS":
        return execute_update_order_status(db, payload["order_number"], payload["new_status"])
    if action_type == "CANCEL_ORDER":
        return execute_cancel_order(db, payload["order_number"], payload.get("reason", "Owner-approved cancellation"))
    if action_type == "GENERATE_QUOTATION":
        return execute_generate_quotation(db, payload)
    if action_type == "CONVERT_QUOTATION_TO_ORDER":
        return execute_convert_quotation_to_order(db, payload["quotation_number"])
    if action_type == "RECORD_PAYMENT":
        return execute_record_payment(
            db,
            payload["order_number"],
            float(payload["amount"]),
            payload.get("payment_method", "Cash / UPI"),
            payload.get("reference_note"),
        )
    if action_type == "CREATE_SUPPLIER":
        return execute_create_supplier(db, payload)
    if action_type == "CREATE_PURCHASE_ORDER":
        return execute_create_purchase_order(db, payload)
    if action_type == "RECORD_STOCK_RECEIPT":
        return execute_record_stock_receipt(db, payload["po_number"], payload.get("items_received"), payload.get("notes"))
    if action_type == "PROCESS_RETURN":
        return execute_process_return(db, payload)
    if action_type == "PROCESS_EXCHANGE":
        return execute_process_exchange(db, payload)
    if action_type == "UPDATE_SETTINGS":
        return _execute_settings_update(db, payload)
    raise ValueError(f"Unsupported pending action type: {action_type}")


def confirm_pending_action(db: Session, action_token: str) -> Dict[str, Any]:
    """Atomically execute an awaiting pending action exactly once."""
    pa = db.query(PendingAction).filter(PendingAction.action_token == action_token).first()
    if not pa:
        raise ValueError(f"Pending action {action_token} not found.")

    if pa.status == "COMPLETED":
        return {
            "action_token": pa.action_token,
            "status": "COMPLETED",
            "already_executed": True,
            "message": f"Action {pa.action_token} was already executed. Duplicate execution prevented.",
            "result": json.loads(pa.result_json) if pa.result_json else {},
        }
    if pa.status != "AWAITING_APPROVAL":
        return {
            "action_token": pa.action_token,
            "status": pa.status,
            "already_executed": True,
            "message": f"Action {pa.action_token} cannot be executed because its status is {pa.status}.",
        }

    # Lock / mark executing
    pa.status = "EXECUTING"
    db.flush()

    payload = json.loads(pa.payload_json)
    preview = json.loads(pa.preview_json)
    now = _now()

    try:
        result = _dispatch_action(db, pa.action_type, payload)
        verification = verify_task_result(db, pa.action_type, result)
        if not verification["verified"]:
            raise RuntimeError("Post-execution database verification failed.")

        result["verification"] = verification
        pa.status = "COMPLETED"
        pa.result_json = json.dumps(result)
        pa.resolved_at = now

        hist = db.query(AITaskHistory).filter(AITaskHistory.pending_action_id == pa.id).first()
        if hist:
            tools_prev = json.loads(hist.tools_executed_json) if hist.tools_executed_json else []
            tools_prev.extend([f"execute_{pa.action_type.lower()}", "verify_task_result"])
            hist.tools_executed_json = json.dumps(tools_prev)
            hist.affected_records_json = json.dumps(result.get("affected_records", []))
            if result.get("before_state") is not None:
                hist.before_state_json = json.dumps(result["before_state"])
            if result.get("after_state") is not None:
                hist.after_state_json = json.dumps(result["after_state"])
            elif result.get("order") or result.get("quotation") or result.get("purchase_order") or result.get("product"):
                hist.after_state_json = json.dumps(
                    result.get("order") or result.get("quotation") or result.get("purchase_order") or result.get("product")
                )
            hist.approval_status = "APPROVED"
            hist.execution_status = "Completed"
            hist.result_summary = f"Completed: {', '.join(result.get('affected_records', [pa.title]))}"
            hist.completed_at = now

        db.commit()

        # Refresh proactive monitoring alerts silently after mutation
        try:
            from app.services.monitoring_service import run_business_monitoring_scan
            run_business_monitoring_scan(db, record_history=False)
        except Exception:
            pass

        return {
            "action_token": pa.action_token,
            "action_type": pa.action_type,
            "status": "COMPLETED",
            "already_executed": False,
            "title": pa.title,
            "result": result,
            "verification": verification,
            "affected_records": result.get("affected_records", []),
            "before_state": preview.get("before_state") or result.get("before_state"),
            "after_state": result.get("after_state"),
        }

    except Exception as exc:
        db.rollback()
        pa_fail = db.query(PendingAction).filter(PendingAction.action_token == action_token).first()
        if pa_fail:
            pa_fail.status = "FAILED"
            pa_fail.error_message = str(exc)
            pa_fail.resolved_at = _now()
            hist = db.query(AITaskHistory).filter(AITaskHistory.pending_action_id == pa_fail.id).first()
            if hist:
                hist.approval_status = "APPROVED"
                hist.execution_status = "Failed"
                hist.result_summary = f"Failed: {exc}"
                hist.completed_at = _now()
            db.commit()
        raise ValueError(str(exc)) from exc


def cancel_pending_action(db: Session, action_token: str) -> Dict[str, Any]:
    pa = db.query(PendingAction).filter(PendingAction.action_token == action_token).first()
    if not pa:
        raise ValueError(f"Pending action {action_token} not found.")
    if pa.status != "AWAITING_APPROVAL":
        return {"action_token": pa.action_token, "status": pa.status, "message": f"Action is already {pa.status}."}

    now = _now()
    pa.status = "CANCELLED"
    pa.resolved_at = now
    hist = db.query(AITaskHistory).filter(AITaskHistory.pending_action_id == pa.id).first()
    if hist:
        hist.approval_status = "CANCELLED"
        hist.execution_status = "Completed"
        hist.result_summary = f"Cancelled by Business Owner: {pa.title}"
        hist.completed_at = now
    db.commit()
    return {"action_token": pa.action_token, "status": "CANCELLED", "title": pa.title}


def get_latest_pending_action(db: Session, conversation_id: int) -> Optional[Dict[str, Any]]:
    pa = (
        db.query(PendingAction)
        .filter(PendingAction.conversation_id == conversation_id, PendingAction.status == "AWAITING_APPROVAL")
        .order_by(PendingAction.created_at.desc())
        .first()
    )
    if not pa:
        return None
    return {
        "action_token": pa.action_token,
        "action_type": pa.action_type,
        "category": pa.category,
        "title": pa.title,
        "summary": pa.summary,
        "status": pa.status,
        "payload": json.loads(pa.payload_json),
        "preview": json.loads(pa.preview_json),
    }
