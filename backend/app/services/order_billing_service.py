"""Orders, Customers, Pricing, Quotations, Invoices, and Payments domain services."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.database import current_tenant_owner_id
from app.models import (
    BusinessSettings,
    Customer,
    InventoryTransaction,
    Invoice,
    Notification,
    Order,
    OrderItem,
    Payment,
    ProductVariant,
    Quotation,
    QuotationItem,
)
from app.pdf_service import generate_invoice_pdf, generate_payment_receipt_pdf, generate_quotation_pdf


def _active_doc_lang(db: Session) -> str:
    s = db.query(BusinessSettings).first()
    if s and s.language in ("en", "te", "hi"):
        return s.language
    return "en"


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _next_sequence(db: Session, model: Any, col: Any, prefix: str, start_num: int = 1001) -> str:
    owner_id = current_tenant_owner_id()
    scoped_prefix = f"{prefix}{owner_id}-" if owner_id and owner_id != 1 else prefix
    rows = db.query(col).all()
    max_num = start_num - 1
    for (val,) in rows:
        if val and val.startswith(scoped_prefix):
            tail = val[len(scoped_prefix):]
            if tail.isdigit():
                max_num = max(max_num, int(tail))
    return f"{scoped_prefix}{max_num + 1}"


def find_customer(db: Session, query: Optional[str] = None, customer_type: Optional[str] = None) -> List[Dict[str, Any]]:
    q = db.query(Customer).options(joinedload(Customer.orders))
    if query:
        like = f"%{query.strip()}%"
        q = q.filter(
            or_(
                Customer.name.ilike(like),
                Customer.business_name.ilike(like),
                Customer.phone.ilike(like),
                Customer.customer_code.ilike(like),
            )
        )
    if customer_type:
        q = q.filter(Customer.customer_type == customer_type.lower())
    customers = q.order_by(Customer.name).all()
    res = []
    for c in customers:
        total_spent = sum(o.total_amount for o in c.orders if o.status != "Cancelled")
        outstanding = sum(max(0.0, o.total_amount - o.paid_amount) for o in c.orders if o.status != "Cancelled")
        res.append({
            "id": c.id,
            "customer_code": c.customer_code,
            "name": c.name,
            "phone": c.phone,
            "email": c.email,
            "customer_type": c.customer_type,
            "business_name": c.business_name,
            "address": c.address,
            "order_count": len(c.orders),
            "total_spent": round(total_spent, 2),
            "outstanding_balance": round(outstanding, 2),
        })
    return res


def execute_create_customer(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    code = _next_sequence(db, Customer, Customer.customer_code, "CUST-", 301)
    c = Customer(
        customer_code=code,
        name=data["name"].strip(),
        phone=data.get("phone"),
        email=data.get("email"),
        customer_type=(data.get("customer_type") or "retail").lower(),
        business_name=data.get("business_name"),
        address=data.get("address"),
        notes=data.get("notes"),
        is_demo=False,
    )
    db.add(c)
    db.flush()
    return {
        "customer": {
            "id": c.id,
            "customer_code": c.customer_code,
            "name": c.name,
            "phone": c.phone,
            "customer_type": c.customer_type,
            "business_name": c.business_name,
        },
        "affected_records": [f"Customer {c.name} ({c.customer_code})"],
    }


def calculate_order_price(
    db: Session,
    items: List[Dict[str, Any]],
    mode: Optional[str] = None,
    custom_discount_percent: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Deterministic pricing & stock validation engine.
    items: [{variant_id, quantity}]
    """
    settings = db.query(BusinessSettings).first()
    active_mode = (mode or (settings.mode if settings else "retail")).lower()

    tier1_qty = settings.wholesale_tier1_qty if settings else 25
    tier1_disc = settings.wholesale_tier1_discount if settings else 5.0
    tier2_qty = settings.wholesale_tier2_qty if settings else 75
    tier2_disc = settings.wholesale_tier2_discount if settings else 10.0

    line_items = []
    subtotal = 0.0
    total_qty = 0
    total_cost = 0.0
    stock_warnings = []
    moq_warnings = []
    all_sufficient = True

    for item in items:
        variant = (
            db.query(ProductVariant)
            .options(joinedload(ProductVariant.product))
            .filter(ProductVariant.id == int(item["variant_id"]))
            .first()
        )
        if not variant:
            raise ValueError(f"Variant ID {item['variant_id']} not found.")
        qty = int(item["quantity"])
        if qty <= 0:
            raise ValueError("Quantity must be greater than zero.")

        prod = variant.product
        unit_price = prod.wholesale_price if active_mode == "wholesale" else prod.retail_price
        line_total = round(unit_price * qty, 2)
        subtotal += line_total
        total_qty += qty
        total_cost += round(prod.purchase_cost * qty, 2)

        shortage = max(0, qty - variant.stock_qty)
        if shortage > 0:
            all_sufficient = False
            stock_warnings.append(
                f"Only {variant.stock_qty} units of {prod.name} ({variant.size}, {variant.color}) are currently available. "
                f"The remaining {shortage} units require restocking."
            )

        if active_mode == "wholesale" and qty < prod.min_wholesale_qty:
            moq_warnings.append(
                f"{prod.name} has a minimum wholesale order quantity of {prod.min_wholesale_qty} units (requested {qty})."
            )

        line_items.append({
            "variant_id": variant.id,
            "product_id": prod.id,
            "product_name": prod.name,
            "sku": variant.sku,
            "size": variant.size,
            "color": variant.color,
            "quantity": qty,
            "available_stock": variant.stock_qty,
            "shortage": shortage,
            "unit_price": unit_price,
            "unit_cost": prod.purchase_cost,
            "line_total": line_total,
        })

    if custom_discount_percent is not None:
        discount_percent = max(0.0, min(50.0, float(custom_discount_percent)))
    elif active_mode == "wholesale":
        if total_qty >= tier2_qty:
            discount_percent = tier2_disc
        elif total_qty >= tier1_qty:
            discount_percent = tier1_disc
        else:
            discount_percent = 0.0
    else:
        discount_percent = 0.0

    discount_amount = round(subtotal * (discount_percent / 100.0), 2)
    final_amount = round(subtotal - discount_amount, 2)
    est_profit = round(final_amount - total_cost, 2)
    margin_pct = round((est_profit / final_amount * 100.0), 2) if final_amount > 0 else 0.0

    return {
        "mode": active_mode,
        "total_quantity": total_qty,
        "subtotal": round(subtotal, 2),
        "discount_percent": discount_percent,
        "discount_amount": discount_amount,
        "final_amount": final_amount,
        "estimated_cost": round(total_cost, 2),
        "estimated_profit": est_profit,
        "profit_margin_percent": margin_pct,
        "all_stock_sufficient": all_sufficient,
        "stock_warnings": stock_warnings,
        "moq_warnings": moq_warnings,
        "items": line_items,
    }


def calculate_profit_margin(db: Session, product_id: int, mode: str = "retail", quantity: int = 1) -> Dict[str, Any]:
    from app.models import Product

    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise ValueError(f"Product ID {product_id} not found.")
    unit_sell = prod.wholesale_price if mode == "wholesale" else prod.retail_price
    settings = db.query(BusinessSettings).first()
    disc_pct = 0.0
    if mode == "wholesale" and settings:
        if quantity >= settings.wholesale_tier2_qty:
            disc_pct = settings.wholesale_tier2_discount
        elif quantity >= settings.wholesale_tier1_qty:
            disc_pct = settings.wholesale_tier1_discount
    effective_unit = round(unit_sell * (1 - disc_pct / 100.0), 2)
    profit_per_unit = round(effective_unit - prod.purchase_cost, 2)
    margin_pct = round((profit_per_unit / effective_unit * 100.0), 2) if effective_unit > 0 else 0.0
    return {
        "product_id": prod.id,
        "product_name": prod.name,
        "mode": mode,
        "quantity": quantity,
        "unit_selling_price": unit_sell,
        "discount_percent": disc_pct,
        "effective_unit_price": effective_unit,
        "purchase_cost": prod.purchase_cost,
        "profit_per_unit": profit_per_unit,
        "total_revenue": round(effective_unit * quantity, 2),
        "total_cost": round(prod.purchase_cost * quantity, 2),
        "total_profit": round(profit_per_unit * quantity, 2),
        "margin_percent": margin_pct,
    }


def execute_create_order(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a validated order, deduct stock once, and generate invoice PDF atomically."""
    customer_id = int(data["customer_id"])
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise ValueError(f"Customer ID {customer_id} not found.")

    pricing = calculate_order_price(
        db,
        data["items"],
        mode=data.get("order_type") or customer.customer_type,
        custom_discount_percent=data.get("discount_percent"),
    )
    if not pricing["all_stock_sufficient"]:
        raise ValueError(" ".join(pricing["stock_warnings"]))

    order_number = _next_sequence(db, Order, Order.order_number, "ORD-", 1029)
    paid_amount = float(data.get("paid_amount") or 0.0)
    total_amt = pricing["final_amount"]
    if paid_amount > total_amt:
        paid_amount = total_amt
    payment_status = "Paid" if paid_amount >= total_amt else ("Partial" if paid_amount > 0 else "Unpaid")

    now = _now()
    order = Order(
        order_number=order_number,
        customer_id=customer.id,
        order_type=pricing["mode"],
        status=data.get("status") or "Confirmed",
        subtotal=pricing["subtotal"],
        discount_percent=pricing["discount_percent"],
        discount_amount=pricing["discount_amount"],
        total_amount=total_amt,
        paid_amount=paid_amount,
        payment_status=payment_status,
        payment_due_date=now + timedelta(days=7),
        source_quotation_id=data.get("source_quotation_id"),
        notes=data.get("notes"),
        is_demo=False,
        created_at=now,
    )
    db.add(order)
    db.flush()

    affected = [f"Order {order_number} (Rs. {total_amt:,.2f})"]
    for li in pricing["items"]:
        variant = db.query(ProductVariant).filter(ProductVariant.id == li["variant_id"]).first()
        # Revalidate stock
        if variant.stock_qty < li["quantity"]:
            raise ValueError(f"Insufficient stock for {li['product_name']} ({li['size']}): {variant.stock_qty} available.")
        prev_qty = variant.stock_qty
        new_qty = prev_qty - li["quantity"]
        variant.stock_qty = new_qty
        variant.last_sold_at = now
        variant.updated_at = now

        db.add(OrderItem(
            order_id=order.id,
            variant_id=variant.id,
            product_name=li["product_name"],
            size=li["size"],
            color=li["color"],
            sku=li["sku"],
            quantity=li["quantity"],
            unit_price=li["unit_price"],
            unit_cost=li["unit_cost"],
            line_total=li["line_total"],
        ))
        db.add(InventoryTransaction(
            variant_id=variant.id,
            change_qty=-li["quantity"],
            previous_qty=prev_qty,
            new_qty=new_qty,
            reason=f"Stock deducted for order {order_number}",
            reference_type="ORDER",
            reference_id=order_number,
        ))
        affected.append(f"{li['sku']} ({prev_qty} -> {new_qty})")

    if paid_amount > 0:
        pay_num = _next_sequence(db, Payment, Payment.payment_number, "PAY-", 1004)
        db.add(Payment(
            payment_number=pay_num,
            order_id=order.id,
            customer_id=customer.id,
            amount=paid_amount,
            payment_method=data.get("payment_method") or "Cash / UPI",
            reference_note=f"Payment at order creation for {order_number}",
        ))

    inv_num = _next_sequence(db, Invoice, Invoice.invoice_number, "INV-", 1028)
    invoice = Invoice(
        invoice_number=inv_num,
        order_id=order.id,
        customer_id=customer.id,
        total_amount=total_amt,
        paid_amount=paid_amount,
        balance_due=round(total_amt - paid_amount, 2),
        issued_at=now,
    )
    db.add(invoice)
    db.flush()
    db.refresh(order)
    db.refresh(invoice)
    invoice.pdf_path = generate_invoice_pdf(invoice, lang=_active_doc_lang(db))
    db.flush()

    affected.append(f"Invoice {inv_num}")
    return {
        "order": order_to_dict(order),
        "invoice": {
            "invoice_number": invoice.invoice_number,
            "total_amount": invoice.total_amount,
            "balance_due": invoice.balance_due,
            "pdf_url": invoice.pdf_path,
        },
        "affected_records": affected,
    }


def order_to_dict(o: Order) -> Dict[str, Any]:
    return {
        "id": o.id,
        "order_number": o.order_number,
        "customer_id": o.customer_id,
        "customer_name": o.customer.name if o.customer else None,
        "customer_phone": o.customer.phone if o.customer else None,
        "customer_business": o.customer.business_name if o.customer else None,
        "order_type": o.order_type,
        "status": o.status,
        "subtotal": o.subtotal,
        "discount_percent": o.discount_percent,
        "discount_amount": o.discount_amount,
        "total_amount": o.total_amount,
        "paid_amount": o.paid_amount,
        "balance_due": round(max(0.0, o.total_amount - o.paid_amount), 2),
        "payment_status": o.payment_status,
        "payment_due_date": o.payment_due_date.isoformat() if o.payment_due_date else None,
        "invoice_number": o.invoice.invoice_number if o.invoice else None,
        "invoice_pdf_url": o.invoice.pdf_path if o.invoice else None,
        "items": [
            {
                "id": it.id,
                "variant_id": it.variant_id,
                "product_name": it.product_name,
                "size": it.size,
                "color": it.color,
                "sku": it.sku,
                "quantity": it.quantity,
                "unit_price": it.unit_price,
                "line_total": it.line_total,
            }
            for it in o.items
        ],
        "is_demo": o.is_demo,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    }


def get_pending_orders(db: Session) -> List[Dict[str, Any]]:
    orders = (
        db.query(Order)
        .options(joinedload(Order.customer), joinedload(Order.items), joinedload(Order.invoice))
        .filter(Order.status.in_(["Pending", "Confirmed", "Processing", "Ready for Pickup"]))
        .order_by(Order.created_at.desc())
        .all()
    )
    return [order_to_dict(o) for o in orders]


def execute_update_order_status(db: Session, order_number: str, new_status: str) -> Dict[str, Any]:
    allowed = {"Pending", "Confirmed", "Processing", "Ready for Pickup", "Completed", "Cancelled"}
    if new_status not in allowed:
        raise ValueError(f"Invalid order status '{new_status}'. Allowed: {', '.join(sorted(allowed))}")
    order = db.query(Order).options(joinedload(Order.items)).filter(Order.order_number == order_number.upper()).first()
    if not order:
        raise ValueError(f"Order {order_number} not found.")
    if new_status == "Cancelled":
        return execute_cancel_order(db, order_number, reason="Cancelled via status update")
    prev_status = order.status
    order.status = new_status
    order.updated_at = _now()
    db.flush()
    return {
        "order_number": order.order_number,
        "before_state": {"status": prev_status},
        "after_state": {"status": new_status},
        "affected_records": [f"Order {order.order_number} ({prev_status} -> {new_status})"],
    }


def execute_cancel_order(db: Session, order_number: str, reason: str = "Owner-approved cancellation") -> Dict[str, Any]:
    order = db.query(Order).options(joinedload(Order.items)).filter(Order.order_number == order_number.upper()).first()
    if not order:
        raise ValueError(f"Order {order_number} not found.")
    if order.status == "Cancelled":
        raise ValueError(f"Order {order_number} is already cancelled.")

    already_restored = (
        db.query(InventoryTransaction)
        .filter(InventoryTransaction.reference_type == "ORDER_CANCEL", InventoryTransaction.reference_id == order.order_number)
        .first()
    )
    if already_restored:
        raise ValueError(f"Stock for order {order_number} was already restored.")

    prev_status = order.status
    order.status = "Cancelled"
    order.updated_at = _now()
    affected = [f"Order {order.order_number} Cancelled"]

    for item in order.items:
        variant = db.query(ProductVariant).filter(ProductVariant.id == item.variant_id).first()
        if variant:
            prev_qty = variant.stock_qty
            variant.stock_qty = prev_qty + item.quantity
            variant.updated_at = _now()
            db.add(InventoryTransaction(
                variant_id=variant.id,
                change_qty=item.quantity,
                previous_qty=prev_qty,
                new_qty=variant.stock_qty,
                reason=f"Stock restored from cancelled order {order.order_number}: {reason}",
                reference_type="ORDER_CANCEL",
                reference_id=order.order_number,
            ))
            affected.append(f"{variant.sku} restored ({prev_qty} -> {variant.stock_qty})")

    db.flush()
    return {
        "order_number": order.order_number,
        "before_state": {"status": prev_status},
        "after_state": {"status": "Cancelled"},
        "affected_records": affected,
    }


def execute_generate_quotation(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a quotation + PDF without deducting inventory."""
    customer = db.query(Customer).filter(Customer.id == int(data["customer_id"])).first()
    if not customer:
        raise ValueError(f"Customer ID {data['customer_id']} not found.")

    mode = (data.get("order_type") or customer.customer_type or "wholesale").lower()
    pricing = calculate_order_price(
        db,
        data["items"],
        mode=mode,
        custom_discount_percent=data.get("discount_percent"),
    )

    qt_num = _next_sequence(db, Quotation, Quotation.quotation_number, "QT-", 1002)
    now = _now()
    has_warn = not pricing["all_stock_sufficient"]
    warn_text = " ".join(pricing["stock_warnings"]) if has_warn else None

    quotation = Quotation(
        quotation_number=qt_num,
        customer_id=customer.id,
        order_type=pricing["mode"],
        status="Confirmed",
        subtotal=pricing["subtotal"],
        discount_percent=pricing["discount_percent"],
        discount_amount=pricing["discount_amount"],
        total_amount=pricing["final_amount"],
        has_stock_warning=has_warn,
        stock_warning_notes=warn_text,
        valid_until=now + timedelta(days=14),
        notes=data.get("notes"),
        is_demo=False,
        created_at=now,
    )
    db.add(quotation)
    db.flush()

    for li in pricing["items"]:
        db.add(QuotationItem(
            quotation_id=quotation.id,
            variant_id=li["variant_id"],
            product_name=li["product_name"],
            size=li["size"],
            color=li["color"],
            sku=li["sku"],
            quantity=li["quantity"],
            available_at_quote=li["available_stock"],
            unit_price=li["unit_price"],
            line_total=li["line_total"],
        ))
    db.flush()
    db.refresh(quotation)
    quotation.pdf_path = generate_quotation_pdf(quotation, lang=_active_doc_lang(db))
    db.flush()

    return {
        "quotation": {
            "id": quotation.id,
            "quotation_number": quotation.quotation_number,
            "customer_name": customer.name,
            "business_name": customer.business_name,
            "subtotal": quotation.subtotal,
            "discount_percent": quotation.discount_percent,
            "discount_amount": quotation.discount_amount,
            "total_amount": quotation.total_amount,
            "has_stock_warning": quotation.has_stock_warning,
            "stock_warning_notes": quotation.stock_warning_notes,
            "pdf_url": quotation.pdf_path,
            "items": pricing["items"],
        },
        "affected_records": [f"Quotation {qt_num} (Rs. {quotation.total_amount:,.2f})"],
    }


def execute_convert_quotation_to_order(db: Session, quotation_number: str) -> Dict[str, Any]:
    qt = (
        db.query(Quotation)
        .options(joinedload(Quotation.items), joinedload(Quotation.customer))
        .filter(Quotation.quotation_number == quotation_number.upper())
        .first()
    )
    if not qt:
        raise ValueError(f"Quotation {quotation_number} not found.")
    if qt.status == "Converted":
        raise ValueError(f"Quotation {quotation_number} has already been converted into an order.")

    result = execute_create_order(
        db,
        {
            "customer_id": qt.customer_id,
            "order_type": qt.order_type,
            "discount_percent": qt.discount_percent,
            "source_quotation_id": qt.id,
            "notes": f"Converted from {qt.quotation_number}",
            "items": [{"variant_id": it.variant_id, "quantity": it.quantity} for it in qt.items],
        },
    )
    qt.status = "Converted"
    qt.updated_at = _now()
    db.flush()
    result["affected_records"].append(f"Quotation {qt.quotation_number} -> Converted")
    return result


def execute_generate_invoice(db: Session, order_number: str) -> Dict[str, Any]:
    order = (
        db.query(Order)
        .options(joinedload(Order.items), joinedload(Order.customer), joinedload(Order.invoice))
        .filter(Order.order_number == order_number.upper())
        .first()
    )
    if not order:
        raise ValueError(f"Order {order_number} not found.")
    if order.invoice:
        if not order.invoice.pdf_path:
            order.invoice.pdf_path = generate_invoice_pdf(order.invoice)
            db.flush()
        inv = order.invoice
    else:
        inv_num = _next_sequence(db, Invoice, Invoice.invoice_number, "INV-", 1028)
        inv = Invoice(
            invoice_number=inv_num,
            order_id=order.id,
            customer_id=order.customer_id,
            total_amount=order.total_amount,
            paid_amount=order.paid_amount,
            balance_due=round(max(0.0, order.total_amount - order.paid_amount), 2),
        )
        db.add(inv)
        db.flush()
        db.refresh(inv)
        inv.pdf_path = generate_invoice_pdf(inv, lang=_active_doc_lang(db))
        db.flush()

    return {
        "invoice": {
            "invoice_number": inv.invoice_number,
            "order_number": order.order_number,
            "customer_name": order.customer.name,
            "total_amount": inv.total_amount,
            "paid_amount": inv.paid_amount,
            "balance_due": inv.balance_due,
            "pdf_url": inv.pdf_path,
        },
        "affected_records": [f"Invoice {inv.invoice_number} for {order.order_number}"],
    }


def execute_record_payment(db: Session, order_number: str, amount: float, payment_method: str = "Cash / UPI", reference_note: Optional[str] = None) -> Dict[str, Any]:
    order = (
        db.query(Order)
        .options(joinedload(Order.customer), joinedload(Order.invoice))
        .filter(Order.order_number == order_number.upper())
        .first()
    )
    if not order:
        raise ValueError(f"Order {order_number} not found.")
    if order.status == "Cancelled":
        raise ValueError(f"Cannot record payment for cancelled order {order_number}.")
    amt = round(float(amount), 2)
    if amt <= 0:
        raise ValueError("Payment amount must be positive.")

    balance = round(order.total_amount - order.paid_amount, 2)
    if balance <= 0:
        raise ValueError(f"Order {order_number} is already paid in full.")
    if amt > balance + 0.01:
        raise ValueError(f"Payment Rs. {amt:,.2f} exceeds remaining balance Rs. {balance:,.2f} for {order_number}.")

    prev_paid = order.paid_amount
    order.paid_amount = round(min(order.total_amount, prev_paid + amt), 2)
    new_balance = round(max(0.0, order.total_amount - order.paid_amount), 2)
    order.payment_status = "Paid" if new_balance <= 0.01 else "Partial"
    order.updated_at = _now()

    pay_num = _next_sequence(db, Payment, Payment.payment_number, "PAY-", 1004)
    payment = Payment(
        payment_number=pay_num,
        order_id=order.id,
        customer_id=order.customer_id,
        amount=amt,
        payment_method=payment_method,
        reference_note=reference_note or f"Owner-confirmed payment for {order.order_number}",
    )
    db.add(payment)
    db.flush()
    db.refresh(payment)
    doc_lang = _active_doc_lang(db)
    receipt_pdf = generate_payment_receipt_pdf(payment, lang=doc_lang)

    if order.invoice:
        order.invoice.paid_amount = order.paid_amount
        order.invoice.balance_due = new_balance
        order.invoice.pdf_path = generate_invoice_pdf(order.invoice, lang=doc_lang)

    if new_balance <= 0.01:
        db.query(Notification).filter(Notification.alert_key == f"payment_due:{order.id}").update(
            {"is_resolved": True, "updated_at": _now()},
            synchronize_session=False,
        )

    db.flush()
    return {
        "payment_number": pay_num,
        "order_number": order.order_number,
        "amount_paid": amt,
        "pdf_url": receipt_pdf,
        "before_state": {"paid_amount": prev_paid, "balance_due": balance},
        "after_state": {"paid_amount": order.paid_amount, "balance_due": new_balance, "payment_status": order.payment_status},
        "affected_records": [f"Payment {pay_num} (Rs. {amt:,.2f}) on {order.order_number}"],
    }


def get_pending_payments(db: Session) -> List[Dict[str, Any]]:
    orders = (
        db.query(Order)
        .options(joinedload(Order.customer))
        .filter(Order.status != "Cancelled", Order.total_amount > Order.paid_amount)
        .order_by(Order.created_at.desc())
        .all()
    )
    now = _now()
    res = []
    for o in orders:
        balance = round(o.total_amount - o.paid_amount, 2)
        overdue = bool(o.payment_due_date and o.payment_due_date < now)
        res.append({
            "order_id": o.id,
            "order_number": o.order_number,
            "customer_name": o.customer.name,
            "business_name": o.customer.business_name,
            "customer_phone": o.customer.phone,
            "order_type": o.order_type,
            "total_amount": o.total_amount,
            "paid_amount": o.paid_amount,
            "balance_due": balance,
            "payment_status": o.payment_status,
            "due_date": o.payment_due_date.isoformat() if o.payment_due_date else None,
            "is_overdue": overdue,
        })
    return res
