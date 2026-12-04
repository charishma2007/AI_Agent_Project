"""Suppliers, Restocking, Purchase Orders, Stock Receipts, Returns, and Exchanges domain services."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.models import (
    BusinessSettings,
    ExchangeRecord,
    InventoryTransaction,
    Notification,
    Order,
    OrderItem,
    Product,
    ProductVariant,
    PurchaseOrder,
    PurchaseOrderItem,
    ReturnRecord,
    StockReceipt,
    StockReceiptItem,
    Supplier,
    SupplierProduct,
)
from app.pdf_service import (
    generate_exchange_receipt_pdf,
    generate_purchase_order_pdf,
    generate_return_receipt_pdf,
)
from app.services.inventory_service import get_low_stock
from app.services.order_billing_service import _next_sequence


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def find_supplier(db: Session, query: Optional[str] = None) -> List[Dict[str, Any]]:
    q = db.query(Supplier).options(joinedload(Supplier.supplier_products).joinedload(SupplierProduct.product))
    if query:
        like = f"%{query.strip()}%"
        q = q.filter(
            or_(
                Supplier.name.ilike(like),
                Supplier.supplier_code.ilike(like),
                Supplier.contact_person.ilike(like),
            )
        )
    suppliers = q.order_by(Supplier.name).all()
    return [
        {
            "id": s.id,
            "supplier_code": s.supplier_code,
            "name": s.name,
            "contact_person": s.contact_person,
            "phone": s.phone,
            "email": s.email,
            "address": s.address,
            "lead_time_days": s.lead_time_days,
            "rating": s.rating,
            "products_supplied": [
                {
                    "product_id": sp.product_id,
                    "product_name": sp.product.name,
                    "unit_cost": sp.unit_cost,
                    "min_order_qty": sp.min_order_qty,
                    "lead_time_days": sp.lead_time_days,
                }
                for sp in s.supplier_products
            ],
        }
        for s in suppliers
    ]


def execute_create_supplier(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    code = _next_sequence(db, Supplier, Supplier.supplier_code, "SUP-", 101)
    sup = Supplier(
        supplier_code=code,
        name=data["name"].strip(),
        contact_person=data.get("contact_person"),
        phone=data.get("phone"),
        email=data.get("email"),
        address=data.get("address"),
        lead_time_days=int(data.get("lead_time_days") or 5),
        rating=float(data.get("rating") or 4.5),
        notes=data.get("notes"),
        is_demo=False,
    )
    db.add(sup)
    db.flush()
    return {
        "supplier": {"id": sup.id, "supplier_code": sup.supplier_code, "name": sup.name, "phone": sup.phone},
        "affected_records": [f"Supplier {sup.name} ({sup.supplier_code})"],
    }


def compare_suppliers(db: Session, product_query: str, quantity: int = 50) -> Dict[str, Any]:
    from app.services.inventory_service import normalize_search_tokens
    q = db.query(Product).filter(Product.is_active == True)
    for tok in normalize_search_tokens(product_query):
        q = q.filter(Product.name.ilike(f"%{tok}%"))
    products = q.all()
    if not products:
        return {"product_query": product_query, "matches": [], "message": "No matching product found in catalog."}

    prod = products[0]
    offers = (
        db.query(SupplierProduct)
        .options(joinedload(SupplierProduct.supplier))
        .filter(SupplierProduct.product_id == prod.id)
        .order_by(SupplierProduct.unit_cost.asc())
        .all()
    )
    if not offers:
        return {"product": prod.name, "offers": [], "message": f"No supplier pricing records found for {prod.name}."}

    rows = []
    for o in offers:
        total_cost = round(o.unit_cost * quantity, 2)
        moq_ok = quantity >= o.min_order_qty
        supplier_notes = o.supplier.notes or ""
        payment_terms = None
        if "Payment terms:" in supplier_notes:
            payment_terms = supplier_notes.split("Payment terms:", 1)[1].strip().rstrip(".")
        rows.append({
            "supplier_id": o.supplier_id,
            "supplier_code": o.supplier.supplier_code,
            "supplier_name": o.supplier.name,
            "unit_cost": o.unit_cost,
            "quantity": quantity,
            "total_cost": total_cost,
            "min_order_qty": o.min_order_qty,
            "moq_satisfied": moq_ok,
            "lead_time_days": o.lead_time_days,
            "rating": o.supplier.rating if o.supplier.rating > 0 else None,
            "payment_terms": payment_terms,
            "supplier_notes": supplier_notes,
        })
    eligible = [r for r in rows if r["moq_satisfied"]]
    recommended = eligible[0] if eligible else rows[0]
    return {
        "product_id": prod.id,
        "product_name": prod.name,
        "requested_quantity": quantity,
        "offers": rows,
        "recommended_supplier": recommended,
    }


def prepare_restock_plan_data(db: Session, category_or_product_filter: Optional[str] = None) -> Dict[str, Any]:
    low_items = get_low_stock(db)
    if category_or_product_filter:
        f = category_or_product_filter.lower()
        low_items = [
            i for i in low_items
            if f in i["product_name"].lower() or (i["category"] and f in i["category"].lower())
        ]

    plan_rows = []
    total_cost = 0.0
    total_units = 0
    for item in low_items:
        qty_needed = max(1, item["recommended_restock_qty"])
        offers = (
            db.query(SupplierProduct)
            .options(joinedload(SupplierProduct.supplier))
            .filter(SupplierProduct.product_id == item["product_id"])
            .order_by(SupplierProduct.unit_cost.asc())
            .all()
        )
        best = offers[0] if offers else None
        unit_cost = best.unit_cost if best else item["purchase_cost"]
        line_cost = round(unit_cost * qty_needed, 2)
        total_cost += line_cost
        total_units += qty_needed
        plan_rows.append({
            **item,
            "recommended_order_qty": qty_needed,
            "recommended_supplier_id": best.supplier_id if best else None,
            "recommended_supplier_name": best.supplier.name if best else "Unassigned",
            "unit_cost": unit_cost,
            "estimated_line_cost": line_cost,
        })

    return {
        "variant_count": len(plan_rows),
        "total_units_to_order": total_units,
        "total_estimated_cost": round(total_cost, 2),
        "items": plan_rows,
    }


def execute_create_purchase_order(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a Purchase Order + PDF without modifying inventory until physical receipt."""
    supplier = db.query(Supplier).filter(Supplier.id == int(data["supplier_id"])).first()
    if not supplier:
        raise ValueError(f"Supplier ID {data['supplier_id']} not found.")

    po_num = _next_sequence(db, PurchaseOrder, PurchaseOrder.po_number, "PO-", 1002)
    now = _now()
    expected_date = now + timedelta(days=supplier.lead_time_days)

    po = PurchaseOrder(
        po_number=po_num,
        supplier_id=supplier.id,
        status="Pending",
        total_amount=0.0,
        expected_delivery_date=expected_date,
        notes=data.get("notes"),
        is_demo=False,
        created_at=now,
    )
    db.add(po)
    db.flush()

    total_amount = 0.0
    affected = [f"Purchase Order {po_num} ({supplier.name})"]
    for it in data["items"]:
        variant = (
            db.query(ProductVariant)
            .options(joinedload(ProductVariant.product))
            .filter(ProductVariant.id == int(it["variant_id"]))
            .first()
        )
        if not variant:
            raise ValueError(f"Variant ID {it['variant_id']} not found.")
        qty = int(it["quantity"])
        if qty <= 0:
            raise ValueError("PO item quantity must be positive.")

        sp = (
            db.query(SupplierProduct)
            .filter(SupplierProduct.supplier_id == supplier.id, SupplierProduct.product_id == variant.product_id)
            .first()
        )
        unit_cost = float(it.get("unit_cost") or (sp.unit_cost if sp else variant.product.purchase_cost))
        line_total = round(unit_cost * qty, 2)
        total_amount += line_total

        db.add(PurchaseOrderItem(
            po_id=po.id,
            variant_id=variant.id,
            product_name=variant.product.name,
            size=variant.size,
            color=variant.color,
            sku=variant.sku,
            ordered_qty=qty,
            received_qty=0,
            unit_cost=unit_cost,
            line_total=line_total,
        ))
        affected.append(f"{qty} x {variant.sku} @ Rs. {unit_cost:,.2f}")

    po.total_amount = round(total_amount, 2)
    db.flush()
    db.refresh(po)
    po.pdf_path = generate_purchase_order_pdf(po)
    db.flush()

    return {
        "purchase_order": {
            "id": po.id,
            "po_number": po.po_number,
            "supplier_name": supplier.name,
            "status": po.status,
            "total_amount": po.total_amount,
            "expected_delivery_date": po.expected_delivery_date.isoformat(),
            "pdf_url": po.pdf_path,
        },
        "affected_records": affected,
    }


def get_pending_purchase_orders(db: Session) -> List[Dict[str, Any]]:
    pos = (
        db.query(PurchaseOrder)
        .options(joinedload(PurchaseOrder.supplier), joinedload(PurchaseOrder.items))
        .filter(PurchaseOrder.status.in_(["Pending", "Partially Received", "Overdue"]))
        .order_by(PurchaseOrder.created_at.desc())
        .all()
    )
    now = _now()
    return [
        {
            "id": po.id,
            "po_number": po.po_number,
            "supplier_id": po.supplier_id,
            "supplier_name": po.supplier.name,
            "status": po.status,
            "total_amount": po.total_amount,
            "expected_delivery_date": po.expected_delivery_date.isoformat() if po.expected_delivery_date else None,
            "is_overdue": bool(po.expected_delivery_date and po.expected_delivery_date < now and po.status != "Received"),
            "pdf_url": po.pdf_path,
            "items": [
                {
                    "id": item.id,
                    "variant_id": item.variant_id,
                    "product_name": item.product_name,
                    "size": item.size,
                    "color": item.color,
                    "sku": item.sku,
                    "ordered_qty": item.ordered_qty,
                    "received_qty": item.received_qty,
                    "remaining_qty": max(0, item.ordered_qty - item.received_qty),
                    "unit_cost": item.unit_cost,
                }
                for item in po.items
            ],
        }
        for po in pos
    ]


def execute_record_stock_receipt(db: Session, po_number: str, items_received: Optional[List[Dict[str, Any]]] = None, notes: Optional[str] = None) -> Dict[str, Any]:
    """Verify remaining PO quantities, prevent duplicate receipts, and update inventory."""
    po = (
        db.query(PurchaseOrder)
        .options(joinedload(PurchaseOrder.items), joinedload(PurchaseOrder.supplier))
        .filter(PurchaseOrder.po_number == po_number.upper())
        .first()
    )
    if not po:
        raise ValueError(f"Purchase order {po_number} not found.")
    if po.status == "Received":
        raise ValueError(f"Purchase order {po_number} has already been fully received. Duplicate receipt prevented.")
    if po.status == "Cancelled":
        raise ValueError(f"Purchase order {po_number} is cancelled.")

    rec_map = {int(i["po_item_id"]): int(i["received_qty"]) for i in (items_received or []) if "po_item_id" in i}
    rec_num = _next_sequence(db, StockReceipt, StockReceipt.receipt_number, "REC-", 1001)
    receipt = StockReceipt(receipt_number=rec_num, po_id=po.id, notes=notes or f"Confirmed receipt for {po.po_number}")
    db.add(receipt)
    db.flush()

    now = _now()
    before_state = []
    after_state = []
    affected = [f"Receipt {rec_num} for {po.po_number}"]
    any_received = False

    for po_item in po.items:
        remaining = po_item.ordered_qty - po_item.received_qty
        if remaining <= 0:
            continue
        qty_to_receive = rec_map.get(po_item.id, remaining) if items_received else remaining
        if qty_to_receive <= 0:
            continue
        if qty_to_receive > remaining:
            raise ValueError(
                f"Cannot receive {qty_to_receive} units for {po_item.sku}: only {remaining} units remaining on {po.po_number}."
            )

        any_received = True
        variant = db.query(ProductVariant).filter(ProductVariant.id == po_item.variant_id).first()
        prev_stock = variant.stock_qty
        variant.stock_qty = prev_stock + qty_to_receive
        variant.updated_at = now
        po_item.received_qty += qty_to_receive

        db.add(StockReceiptItem(
            receipt_id=receipt.id,
            po_item_id=po_item.id,
            variant_id=variant.id,
            received_qty=qty_to_receive,
            condition="Good",
        ))
        db.add(InventoryTransaction(
            variant_id=variant.id,
            change_qty=qty_to_receive,
            previous_qty=prev_stock,
            new_qty=variant.stock_qty,
            reason=f"Stock received from {po.po_number} ({rec_num})",
            reference_type="PO_RECEIPT",
            reference_id=po.po_number,
        ))
        if variant.stock_qty > variant.low_stock_threshold:
            db.query(Notification).filter(
                Notification.alert_key.in_([f"low_stock:{variant.id}", f"out_of_stock:{variant.id}"])
            ).update({"is_resolved": True, "updated_at": now}, synchronize_session=False)

        before_state.append({"sku": variant.sku, "stock_qty": prev_stock})
        after_state.append({"sku": variant.sku, "stock_qty": variant.stock_qty})
        affected.append(f"{variant.sku} (+{qty_to_receive}: {prev_stock} -> {variant.stock_qty})")

    if not any_received:
        raise ValueError(f"No remaining items to receive on {po.po_number}.")

    all_done = all(it.received_qty >= it.ordered_qty for it in po.items)
    po.status = "Received" if all_done else "Partially Received"
    po.updated_at = now
    if all_done:
        db.query(Notification).filter(Notification.alert_key == f"overdue_po:{po.id}").update(
            {"is_resolved": True, "updated_at": now},
            synchronize_session=False,
        )
    db.flush()

    return {
        "receipt_number": rec_num,
        "po_number": po.po_number,
        "po_status": po.status,
        "before_state": before_state,
        "after_state": after_state,
        "affected_records": affected,
    }


def check_return_eligibility(
    db: Session,
    order_number: str,
    variant_id: Optional[int] = None,
    quantity: int = 1,
) -> Dict[str, Any]:
    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.customer))
        .filter(Order.order_number == order_number.upper())
        .first()
    )
    if not order:
        return {"eligible": False, "reason": f"Order {order_number} not found."}
    if order.status == "Cancelled":
        return {"eligible": False, "reason": f"Order {order_number} is cancelled."}

    settings = db.query(BusinessSettings).first()
    window_days = settings.return_window_days if settings else 14
    days_since = (_now() - order.created_at).days

    if variant_id is None:
        items_status = []
        for oi in order.items:
            prev_ret = db.query(ReturnRecord).filter(ReturnRecord.order_id == order.id, ReturnRecord.variant_id == oi.variant_id).all()
            prev_exc = db.query(ExchangeRecord).filter(ExchangeRecord.order_id == order.id, ExchangeRecord.original_variant_id == oi.variant_id).all()
            returned = sum(r.quantity for r in prev_ret) + sum(e.quantity for e in prev_exc)
            rem = oi.quantity - returned
            items_status.append({
                "variant_id": oi.variant_id,
                "sku": oi.sku,
                "product_name": oi.product_name,
                "size": oi.size,
                "color": oi.color,
                "purchased_qty": oi.quantity,
                "already_returned_qty": returned,
                "remaining_returnable_qty": rem,
                "unit_price": oi.unit_price,
                "eligible": rem > 0 and days_since <= window_days,
            })
        return {
            "order_number": order.order_number,
            "customer_name": order.customer.name,
            "days_since_order": days_since,
            "policy_window_days": window_days,
            "eligible": any(i["eligible"] for i in items_status),
            "items": items_status,
        }

    order_item = next((i for i in order.items if i.variant_id == variant_id), None)
    if not order_item:
        return {"eligible": False, "reason": f"Variant ID {variant_id} was not part of order {order_number}."}

    prev_returns = (
        db.query(ReturnRecord)
        .filter(ReturnRecord.order_id == order.id, ReturnRecord.variant_id == variant_id)
        .all()
    )
    prev_exchanges = (
        db.query(ExchangeRecord)
        .filter(ExchangeRecord.order_id == order.id, ExchangeRecord.original_variant_id == variant_id)
        .all()
    )
    already_returned_qty = sum(r.quantity for r in prev_returns) + sum(e.quantity for e in prev_exchanges)
    remaining_qty = order_item.quantity - already_returned_qty

    eligible = quantity > 0 and quantity <= remaining_qty and days_since <= window_days
    reason = "Eligible for return/exchange."
    if quantity > remaining_qty:
        reason = f"Requested quantity ({quantity}) exceeds remaining returnable quantity ({remaining_qty})."
    elif days_since > window_days:
        reason = f"Order is {days_since} days old, exceeding the configured {window_days}-day return policy window."

    return {
        "eligible": eligible,
        "reason": reason,
        "order_number": order.order_number,
        "customer_name": order.customer.name,
        "purchased_qty": order_item.quantity,
        "already_returned_qty": already_returned_qty,
        "remaining_returnable_qty": remaining_qty,
        "unit_price": order_item.unit_price,
        "days_since_order": days_since,
        "policy_window_days": window_days,
    }


def execute_process_return(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    order_number = data["order_number"].upper()
    variant_id = int(data["variant_id"])
    qty = int(data["quantity"])
    condition = (data.get("condition") or "RESELLABLE").upper()
    if condition not in {"RESELLABLE", "DAMAGED"}:
        raise ValueError("Returned product condition must be RESELLABLE or DAMAGED.")

    elig = check_return_eligibility(db, order_number, variant_id, qty)
    if not elig["eligible"]:
        raise ValueError(elig["reason"])

    order = db.query(Order).filter(Order.order_number == order_number).first()
    variant = db.query(ProductVariant).options(joinedload(ProductVariant.product)).filter(ProductVariant.id == variant_id).first()

    refund_amount = round(elig["unit_price"] * qty, 2)
    ret_num = _next_sequence(db, ReturnRecord, ReturnRecord.return_number, "RET-", 1002)
    ret = ReturnRecord(
        return_number=ret_num,
        order_id=order.id,
        customer_id=order.customer_id,
        variant_id=variant.id,
        quantity=qty,
        reason=data.get("reason") or "Owner-approved return",
        condition=condition,
        refund_amount=refund_amount,
        refund_status="Recorded (Manual Settlement)",
        status="Completed",
        is_demo=False,
    )
    db.add(ret)

    prev_stock = variant.stock_qty
    prev_damaged = variant.damaged_qty
    if condition == "RESELLABLE":
        variant.stock_qty = prev_stock + qty
        db.add(InventoryTransaction(
            variant_id=variant.id,
            change_qty=qty,
            previous_qty=prev_stock,
            new_qty=variant.stock_qty,
            reason=f"Resellable return {ret_num} from {order_number}",
            reference_type="RETURN",
            reference_id=ret_num,
        ))
    else:
        variant.damaged_qty = prev_damaged + qty
        db.add(InventoryTransaction(
            variant_id=variant.id,
            change_qty=0,
            previous_qty=prev_stock,
            new_qty=prev_stock,
            reason=f"Damaged return {ret_num} (+{qty} damaged stock, sellable stock unchanged)",
            reference_type="RETURN_DAMAGED",
            reference_id=ret_num,
        ))

    variant.updated_at = _now()
    db.flush()
    db.refresh(ret)
    ret.receipt_pdf_path = generate_return_receipt_pdf(ret)
    db.flush()

    return {
        "return_number": ret_num,
        "condition": condition,
        "refund_amount": refund_amount,
        "pdf_url": ret.receipt_pdf_path,
        "before_state": {"stock_qty": prev_stock, "damaged_qty": prev_damaged},
        "after_state": {"stock_qty": variant.stock_qty, "damaged_qty": variant.damaged_qty},
        "affected_records": [f"Return {ret_num} ({variant.sku}, {condition})"],
    }


def execute_process_exchange(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    order_number = data["order_number"].upper()
    orig_id = int(data["original_variant_id"])
    repl_id = int(data["replacement_variant_id"])
    qty = int(data["quantity"])
    condition = (data.get("returned_condition") or "RESELLABLE").upper()
    if condition not in {"RESELLABLE", "DAMAGED"}:
        raise ValueError("Returned product condition must be RESELLABLE or DAMAGED.")

    elig = check_return_eligibility(db, order_number, orig_id, qty)
    if not elig["eligible"]:
        raise ValueError(elig["reason"])

    order = db.query(Order).filter(Order.order_number == order_number).first()
    orig_var = db.query(ProductVariant).options(joinedload(ProductVariant.product)).filter(ProductVariant.id == orig_id).first()
    repl_var = db.query(ProductVariant).options(joinedload(ProductVariant.product)).filter(ProductVariant.id == repl_id).first()
    if not repl_var:
        raise ValueError(f"Replacement variant ID {repl_id} not found.")
    if orig_var.id == repl_var.id:
        raise ValueError("Original and replacement variants cannot be identical.")
    if repl_var.stock_qty < qty:
        raise ValueError(
            f"Insufficient replacement stock for {repl_var.product.name} ({repl_var.size}, {repl_var.color}): "
            f"available {repl_var.stock_qty}, requested {qty}."
        )

    repl_unit_price = repl_var.product.wholesale_price if order.order_type == "wholesale" else repl_var.product.retail_price
    orig_unit_price = elig["unit_price"]
    price_diff = round((repl_unit_price - orig_unit_price) * qty, 2)

    exc_num = _next_sequence(db, ExchangeRecord, ExchangeRecord.exchange_number, "EXC-", 1001)
    exc = ExchangeRecord(
        exchange_number=exc_num,
        order_id=order.id,
        customer_id=order.customer_id,
        original_variant_id=orig_var.id,
        replacement_variant_id=repl_var.id,
        quantity=qty,
        reason=data.get("reason") or "Size/variant exchange",
        returned_condition=condition,
        price_difference=price_diff,
        status="Completed",
        is_demo=False,
    )
    db.add(exc)

    orig_prev = orig_var.stock_qty
    repl_prev = repl_var.stock_qty
    now = _now()

    if condition == "RESELLABLE":
        orig_var.stock_qty = orig_prev + qty
        db.add(InventoryTransaction(
            variant_id=orig_var.id,
            change_qty=qty,
            previous_qty=orig_prev,
            new_qty=orig_var.stock_qty,
            reason=f"Returned item from exchange {exc_num}",
            reference_type="EXCHANGE_IN",
            reference_id=exc_num,
        ))
    else:
        orig_var.damaged_qty += qty

    repl_var.stock_qty = repl_prev - qty
    repl_var.last_sold_at = now
    db.add(InventoryTransaction(
        variant_id=repl_var.id,
        change_qty=-qty,
        previous_qty=repl_prev,
        new_qty=repl_var.stock_qty,
        reason=f"Replacement issued for exchange {exc_num}",
        reference_type="EXCHANGE_OUT",
        reference_id=exc_num,
    ))

    orig_var.updated_at = now
    repl_var.updated_at = now

    if price_diff != 0:
        order.total_amount = round(max(0.0, order.total_amount + price_diff), 2)
        order.payment_status = "Paid" if order.paid_amount >= order.total_amount else "Partial"

    db.flush()
    db.refresh(exc)
    exc.receipt_pdf_path = generate_exchange_receipt_pdf(exc)
    db.flush()

    return {
        "exchange_number": exc_num,
        "order_number": order_number,
        "price_difference": price_diff,
        "pdf_url": exc.receipt_pdf_path,
        "before_state": {
            orig_var.sku: orig_prev,
            repl_var.sku: repl_prev,
        },
        "after_state": {
            orig_var.sku: orig_var.stock_qty,
            repl_var.sku: repl_var.stock_qty,
        },
        "affected_records": [
            f"Exchange {exc_num}",
            f"{orig_var.sku} ({orig_prev} -> {orig_var.stock_qty})",
            f"{repl_var.sku} ({repl_prev} -> {repl_var.stock_qty})",
        ],
    }
