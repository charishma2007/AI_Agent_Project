"""Incremental, idempotent sample data for the owner workspace."""

from datetime import timedelta

from sqlalchemy.orm import Session

from app.models import (
    Customer,
    ExchangeRecord,
    InventoryTransaction,
    Invoice,
    Order,
    OrderItem,
    Payment,
    Product,
    ProductImage,
    ProductVariant,
    PurchaseOrder,
    PurchaseOrderItem,
    Quotation,
    QuotationItem,
    ReturnRecord,
    Supplier,
    SupplierProduct,
)
from app.pdf_service import (
    generate_exchange_receipt_pdf,
    generate_invoice_pdf,
    generate_purchase_order_pdf,
    generate_quotation_pdf,
    generate_return_receipt_pdf,
)


DEMO_IMAGE_FILES = {
    "RK-MCS": "casual-shirt.jpg",
    "RK-FMS": "formal-shirt.jpg",
    "RK-OVT": "t-shirt.jpg",
    "RK-POL": "polo-shirt.jpg",
    "RK-SFJ": "denim-jeans.jpg",
    "RK-CRG": "cargo-pants.jpg",
    "RK-LMS": "linen-shirt.jpg",
    "RK-WPT": "printed-tunic.jpg",
    "RK-EAS": "anarkali.jpg",
    "RK-WKT": "cotton-kurti.jpg",
    "RK-KPW": "kids-festive.jpg",
    "RK-CSK": "socks.jpg",
    "RK-LBT": "leather-belt.jpg",
    "RK-LWL": "leather-wallet.jpg",
    "RK-SFS": "silk-saree.jpg",
    "RK-DMJ": "denim-jacket.jpg",
    "RK-CHN": "tailored-trousers.jpg",
    "RK-PLZ": "palazzo-pants.jpg",
    "RK-KCK": "kids-kurta.jpg",
    "RK-LLF": "leather-loafers.jpg",
    "RK-CSN": "canvas-sneakers.jpg",
    "RK-WST": "wool-stole.jpg",
    "RK-ASK": "sports-socks.jpg",
    "RK-HLT": "leather-tote.jpg",
    "RK-ENJ": "nehru-jacket.jpg",
}

SUPPLIER_SAMPLES = [
    {
        "code": "SUP-D",
        "name": "South Loom Knits",
        "contact": "Meena Krishnan",
        "phone": "+91-00000-00004",
        "email": "orders@southloom.demo",
        "address": "Tiruppur, Tamil Nadu",
        "lead_time": 6,
        "terms": "30% advance, balance on dispatch",
        "specialty": "Demo supplier specializing in knitwear and cotton shirts.",
    },
    {
        "code": "SUP-E",
        "name": "Deccan Ethnic Apparel",
        "contact": "Kavita Rao",
        "phone": "+91-00000-00005",
        "email": "sales@deccanethnic.demo",
        "address": "Hyderabad, Telangana",
        "lead_time": 8,
        "terms": "Net 15 days from delivery",
        "specialty": "Demo supplier specializing in kurtis, festive wear, and kids' apparel.",
    },
    {
        "code": "SUP-F",
        "name": "Leather & Sole Collective",
        "contact": "Imran Shaikh",
        "phone": "+91-00000-00006",
        "email": "orders@leathersole.demo",
        "address": "Agra, Uttar Pradesh",
        "lead_time": 7,
        "terms": "50% advance, balance within 7 days of delivery",
        "specialty": "Demo supplier specializing in leather accessories and footwear.",
    },
]

SUPPLIER_OFFERS = {
    "SUP-D": [
        ("RK-MCS", 295, 20, 6),
        ("RK-OVT", 205, 24, 6),
        ("RK-POL", 305, 24, 6),
        ("RK-CSK", 78, 50, 5),
        ("RK-ASK", 65, 100, 5),
    ],
    "SUP-E": [
        ("RK-WPT", 360, 12, 8),
        ("RK-EAS", 950, 10, 8),
        ("RK-WKT", 290, 12, 7),
        ("RK-KPW", 470, 10, 8),
        ("RK-SFS", 1780, 5, 10),
        ("RK-KCK", 350, 10, 7),
    ],
    "SUP-F": [
        ("RK-LBT", 320, 10, 7),
        ("RK-LWL", 390, 10, 7),
        ("RK-LLF", 995, 6, 9),
        ("RK-CSN", 705, 8, 6),
        ("RK-HLT", 1390, 5, 10),
    ],
}


def _must_get_variant(db: Session, sku: str) -> ProductVariant:
    variant = db.query(ProductVariant).filter(ProductVariant.sku == sku).first()
    if not variant:
        raise ValueError(f"Required demo variant {sku} is missing.")
    return variant


def _must_get_customer(db: Session, code: str) -> Customer:
    customer = db.query(Customer).filter(Customer.customer_code == code).first()
    if not customer:
        raise ValueError(f"Required demo customer {code} is missing.")
    return customer


def _must_get_product(db: Session, prefix: str) -> Product:
    product = db.query(Product).filter(Product.sku_prefix == prefix).first()
    if not product:
        raise ValueError(f"Required demo product {prefix} is missing.")
    return product


def _seed_demo_images(db: Session, settings) -> None:
    for prefix, filename in DEMO_IMAGE_FILES.items():
        product = (
            db.query(Product)
            .filter(Product.sku_prefix == prefix, Product.is_demo == True)
            .first()
        )
        if not product:
            continue
        image_path = settings.uploads_dir / "products" / filename
        if not image_path.is_file():
            raise FileNotFoundError(f"Demo product photo is missing: {image_path}")
        image_url = f"/uploads/products/{filename}"
        primary = (
            db.query(ProductImage)
            .filter(ProductImage.product_id == product.id, ProductImage.is_primary == True)
            .first()
        )
        if primary:
            primary.image_url = image_url
        else:
            db.add(ProductImage(product_id=product.id, image_url=image_url, is_primary=True))


def _seed_demo_suppliers(db: Session) -> dict:
    supplier_map = {}
    for sample in SUPPLIER_SAMPLES:
        supplier = db.query(Supplier).filter(Supplier.supplier_code == sample["code"]).first()
        if supplier and not supplier.is_demo:
            continue
        if not supplier:
            supplier = Supplier(
                supplier_code=sample["code"],
                name=sample["name"],
                contact_person=sample["contact"],
                phone=sample["phone"],
                email=sample["email"],
                address=sample["address"],
                lead_time_days=sample["lead_time"],
                rating=0.0,
                notes=f'{sample["specialty"]} Payment terms: {sample["terms"]}.',
                is_demo=True,
            )
            db.add(supplier)
            db.flush()
        else:
            supplier.phone = sample["phone"]
        supplier_map[sample["code"]] = supplier

    terms_by_code = {
        "SUP-A": "Net 15 days from delivery",
        "SUP-B": "50% advance, balance on dispatch",
        "SUP-C": "Net 30 days from invoice",
    }
    for code, terms in terms_by_code.items():
        supplier = db.query(Supplier).filter(
            Supplier.supplier_code == code,
            Supplier.is_demo == True,
        ).first()
        if supplier and "Payment terms:" not in (supplier.notes or ""):
            supplier.notes = f"{supplier.notes or ''} Payment terms: {terms}."
    return supplier_map


def _seed_supplier_offers(db: Session, supplier_map: dict) -> None:
    for supplier_code, offers in SUPPLIER_OFFERS.items():
        supplier = supplier_map.get(supplier_code)
        if not supplier:
            continue
        for prefix, unit_cost, min_order_qty, lead_time_days in offers:
            product = _must_get_product(db, prefix)
            existing = db.query(SupplierProduct).filter(
                SupplierProduct.supplier_id == supplier.id,
                SupplierProduct.product_id == product.id,
            ).first()
            if not existing:
                db.add(SupplierProduct(
                    supplier_id=supplier.id,
                    product_id=product.id,
                    unit_cost=unit_cost,
                    min_order_qty=min_order_qty,
                    lead_time_days=lead_time_days,
                ))


ORDER_SAMPLES = [
    {
        "number": "DEMO-ORD-001",
        "invoice": "DEMO-INV-001",
        "customer": "CUST-102",
        "order_type": "retail",
        "status": "Completed",
        "created_days_ago": 6,
        "discount_percent": 0.0,
        "paid_amount": 3494.0,
        "payments": [("DEMO-PAY-001A", 3494.0, "UPI", 6)],
        "items": [
            ("RK-MCS-BLU-M", 2, 799.0),
            ("RK-CSK-BLA-FREESIZE", 3, 299.0),
            ("RK-LBT-CHE-34", 1, 999.0),
        ],
    },
    {
        "number": "DEMO-ORD-002",
        "invoice": "DEMO-INV-002",
        "customer": "CUST-201",
        "order_type": "wholesale",
        "status": "Completed",
        "created_days_ago": 3,
        "discount_percent": 5.0,
        "paid_amount": 3000.0,
        "payments": [
            ("DEMO-PAY-002A", 1500.0, "NEFT", 3),
            ("DEMO-PAY-002B", 1500.0, "UPI", 2),
        ],
        "items": [("RK-FMS-WHI-M", 20, 720.0)],
    },
    {
        "number": "DEMO-ORD-003",
        "invoice": "DEMO-INV-003",
        "customer": "CUST-104",
        "order_type": "retail",
        "status": "Confirmed",
        "created_days_ago": 1,
        "discount_percent": 0.0,
        "paid_amount": 0.0,
        "payments": [],
        "items": [
            ("RK-EAS-MAR-M", 1, 2499.0),
            ("RK-WKT-MUS-M", 1, 849.0),
        ],
    },
]


def _seed_demo_orders(db: Session, now) -> None:
    for sample in ORDER_SAMPLES:
        if db.query(Order).filter(Order.order_number == sample["number"]).first():
            continue
        occupied = (
            db.query(Invoice).filter(Invoice.invoice_number == sample["invoice"]).first()
            or any(
                db.query(Payment).filter(Payment.payment_number == payment[0]).first()
                for payment in sample["payments"]
            )
        )
        if occupied:
            continue
        customer = _must_get_customer(db, sample["customer"])
        items = []
        subtotal = 0.0
        for sku, quantity, unit_price in sample["items"]:
            variant = _must_get_variant(db, sku)
            line_total = round(quantity * unit_price, 2)
            subtotal += line_total
            items.append((variant, quantity, unit_price, line_total))
        discount_amount = round(subtotal * sample["discount_percent"] / 100, 2)
        total_amount = round(subtotal - discount_amount, 2)
        paid_amount = sample["paid_amount"]
        if paid_amount > total_amount:
            raise ValueError(f"Demo payments exceed the total for {sample['number']}.")
        created_at = now - timedelta(days=sample["created_days_ago"])
        order = Order(
            order_number=sample["number"],
            customer_id=customer.id,
            order_type=sample["order_type"],
            status=sample["status"],
            subtotal=round(subtotal, 2),
            discount_percent=sample["discount_percent"],
            discount_amount=discount_amount,
            total_amount=total_amount,
            paid_amount=paid_amount,
            payment_status="Paid" if paid_amount >= total_amount else "Partial" if paid_amount else "Unpaid",
            payment_due_date=created_at + timedelta(days=14) if paid_amount < total_amount else None,
            notes="Clearly marked demonstration order; no stock movement is implied.",
            is_demo=True,
            created_at=created_at,
        )
        db.add(order)
        db.flush()
        for variant, quantity, unit_price, line_total in items:
            if order.status == "Completed":
                if variant.stock_qty < quantity:
                    raise ValueError(f"Insufficient demo stock for completed order {order.order_number}: {variant.sku}.")
                previous_stock = variant.stock_qty
                variant.stock_qty -= quantity
                variant.last_sold_at = created_at
                db.add(InventoryTransaction(
                    variant_id=variant.id,
                    change_qty=-quantity,
                    previous_qty=previous_stock,
                    new_qty=variant.stock_qty,
                    reason=f"Demo completed order {order.order_number}",
                    reference_type="ORDER",
                    reference_id=order.order_number,
                    notes="Demonstration sale stock movement.",
                    created_at=created_at,
                ))
            db.add(OrderItem(
                order_id=order.id,
                variant_id=variant.id,
                product_name=variant.product.name,
                size=variant.size,
                color=variant.color,
                sku=variant.sku,
                quantity=quantity,
                unit_price=unit_price,
                unit_cost=variant.product.purchase_cost,
                line_total=line_total,
            ))
        invoice = Invoice(
            invoice_number=sample["invoice"],
            order_id=order.id,
            customer_id=customer.id,
            total_amount=total_amount,
            paid_amount=paid_amount,
            balance_due=round(total_amount - paid_amount, 2),
            issued_at=created_at,
        )
        db.add(invoice)
        for payment_number, amount, method, days_ago in sample["payments"]:
            db.add(Payment(
                payment_number=payment_number,
                order_id=order.id,
                customer_id=customer.id,
                amount=amount,
                payment_method=method,
                reference_note="Demo payment entry",
                recorded_at=now - timedelta(days=days_ago),
            ))
        db.flush()
        invoice.pdf_path = generate_invoice_pdf(invoice)


QUOTATION_SAMPLES = [
    ("DEMO-QT-002", "CUST-202", "RK-MCS-BLU-M", 15, 450.0, 0.0),
    ("DEMO-QT-003", "CUST-201", "RK-FMS-WHI-M", 25, 720.0, 5.0),
    ("DEMO-QT-004", "CUST-203", "RK-EAS-MAR-L", 12, 1450.0, 0.0),
    ("DEMO-QT-005", "CUST-202", "RK-KPW-PEA-4-5Y", 10, 780.0, 0.0),
    ("DEMO-QT-006", "CUST-203", "RK-LLF-MOC-UK8", 6, 1550.0, 0.0),
]


def _seed_demo_quotations(db: Session, now) -> None:
    for number, customer_code, sku, quantity, unit_price, discount_percent in QUOTATION_SAMPLES:
        if db.query(Quotation).filter(Quotation.quotation_number == number).first():
            continue
        customer = _must_get_customer(db, customer_code)
        variant = _must_get_variant(db, sku)
        subtotal = round(quantity * unit_price, 2)
        discount_amount = round(subtotal * discount_percent / 100, 2)
        quote = Quotation(
            quotation_number=number,
            customer_id=customer.id,
            order_type="wholesale",
            status="Confirmed",
            subtotal=subtotal,
            discount_percent=discount_percent,
            discount_amount=discount_amount,
            total_amount=round(subtotal - discount_amount, 2),
            has_stock_warning=False,
            valid_until=now + timedelta(days=14),
            notes="Demonstration quotation; availability is a snapshot at creation.",
            is_demo=True,
            created_at=now - timedelta(days=1),
        )
        db.add(quote)
        db.flush()
        db.add(QuotationItem(
            quotation_id=quote.id,
            variant_id=variant.id,
            product_name=variant.product.name,
            size=variant.size,
            color=variant.color,
            sku=variant.sku,
            quantity=quantity,
            available_at_quote=variant.stock_qty,
            unit_price=unit_price,
            line_total=subtotal,
        ))
        db.flush()
        quote.pdf_path = generate_quotation_pdf(quote)


PURCHASE_ORDER_SAMPLES = [
    ("DEMO-PO-001", "SUP-D", "RK-POL-NAV-M", 12, 305.0, 6),
    ("DEMO-PO-002", "SUP-E", "RK-EAS-MAR-M", 10, 950.0, 8),
    ("DEMO-PO-003", "SUP-F", "RK-LBT-CHE-34", 10, 320.0, 7),
    ("DEMO-PO-004", "SUP-D", "RK-CSK-BLA-FREESIZE", 30, 78.0, 5),
]


def _seed_demo_purchase_orders(db: Session, supplier_map: dict, now) -> None:
    for number, supplier_code, sku, quantity, unit_cost, lead_time_days in PURCHASE_ORDER_SAMPLES:
        if db.query(PurchaseOrder).filter(PurchaseOrder.po_number == number).first():
            continue
        supplier = supplier_map.get(supplier_code)
        if not supplier:
            continue
        variant = _must_get_variant(db, sku)
        purchase_order = PurchaseOrder(
            po_number=number,
            supplier_id=supplier.id,
            status="Pending",
            total_amount=round(quantity * unit_cost, 2),
            expected_delivery_date=now + timedelta(days=lead_time_days),
            notes="Demonstration purchase order; inventory changes only on receipt.",
            is_demo=True,
            created_at=now - timedelta(days=1),
        )
        db.add(purchase_order)
        db.flush()
        db.add(PurchaseOrderItem(
            po_id=purchase_order.id,
            variant_id=variant.id,
            product_name=variant.product.name,
            size=variant.size,
            color=variant.color,
            sku=variant.sku,
            ordered_qty=quantity,
            received_qty=0,
            unit_cost=unit_cost,
            line_total=round(quantity * unit_cost, 2),
        ))
        db.flush()
        purchase_order.pdf_path = generate_purchase_order_pdf(purchase_order)


RETURN_SAMPLES = [
    ("DEMO-RET-001", "DEMO-ORD-001", "RK-MCS-BLU-M", 1, "RESELLABLE", "Demo size return; item inspected and resellable.", 799.0, 1),
    ("DEMO-RET-002", "DEMO-ORD-001", "RK-CSK-BLA-FREESIZE", 1, "RESELLABLE", "Demo return; item inspected and resellable.", 299.0, 1),
    ("DEMO-RET-003", "DEMO-ORD-001", "RK-LBT-CHE-34", 1, "RESELLABLE", "Demo accessory return; item inspected and resellable.", 999.0, 1),
    ("DEMO-RET-004", "DEMO-ORD-002", "RK-FMS-WHI-M", 1, "RESELLABLE", "Demo wholesale return; item inspected and resellable.", 720.0, 1),
    ("DEMO-RET-005", "DEMO-ORD-002", "RK-FMS-WHI-M", 1, "RESELLABLE", "Second demo wholesale return, inspected and resellable.", 720.0, 1),
]


def _seed_demo_returns(db: Session, now) -> None:
    for number, order_number, sku, quantity, condition, reason, refund_amount, days_ago in RETURN_SAMPLES:
        if db.query(ReturnRecord).filter(ReturnRecord.return_number == number).first():
            continue
        order = db.query(Order).filter(
            Order.order_number == order_number,
            Order.is_demo == True,
        ).first()
        if not order:
            continue
        variant = _must_get_variant(db, sku)
        order_item = db.query(OrderItem).filter(
            OrderItem.order_id == order.id,
            OrderItem.variant_id == variant.id,
        ).first()
        if not order_item or quantity > order_item.quantity:
            raise ValueError(f"Demo return {number} does not match an order item quantity.")
        return_record = ReturnRecord(
            return_number=number,
            order_id=order.id,
            customer_id=order.customer_id,
            variant_id=variant.id,
            quantity=quantity,
            reason=reason,
            condition=condition,
            refund_amount=refund_amount,
            refund_status="Recorded (Manual Settlement)",
            status="Completed",
            is_demo=True,
            created_at=now - timedelta(days=days_ago),
        )
        db.add(return_record)
        previous_stock = variant.stock_qty
        previous_damaged = variant.damaged_qty
        if condition == "RESELLABLE":
            variant.stock_qty += quantity
            transaction_type = "RETURN"
            change_qty = quantity
        else:
            variant.damaged_qty += quantity
            transaction_type = "RETURN_DAMAGED"
            change_qty = 0
        db.add(InventoryTransaction(
            variant_id=variant.id,
            change_qty=change_qty,
            previous_qty=previous_stock,
            new_qty=variant.stock_qty,
            reason=f"Demo return {number} from {order_number}",
            reference_type=transaction_type,
            reference_id=number,
            notes=f"Damaged quantity before return: {previous_damaged}",
            created_at=return_record.created_at,
        ))
        db.flush()
        return_record.receipt_pdf_path = generate_return_receipt_pdf(return_record)

    exchange_number = "DEMO-EXC-001"
    if db.query(ExchangeRecord).filter(
        ExchangeRecord.exchange_number == exchange_number,
    ).first():
        return
    order = db.query(Order).filter(
        Order.order_number == "DEMO-ORD-001",
        Order.is_demo == True,
    ).first()
    if not order:
        return
    original = _must_get_variant(db, "RK-MCS-BLU-M")
    replacement = _must_get_variant(db, "RK-MCS-BLU-XL")
    exchange_quantity = 1
    original_order_item = db.query(OrderItem).filter(
        OrderItem.order_id == order.id,
        OrderItem.variant_id == original.id,
    ).first()
    already_returned = db.query(ReturnRecord).filter(
        ReturnRecord.order_id == order.id,
        ReturnRecord.variant_id == original.id,
    ).all()
    if (
        not original_order_item
        or sum(record.quantity for record in already_returned) + exchange_quantity > original_order_item.quantity
        or replacement.stock_qty < exchange_quantity
    ):
        raise ValueError("Demo exchange does not satisfy the order quantity or replacement stock.")
    exchange = ExchangeRecord(
        exchange_number=exchange_number,
        order_id=order.id,
        customer_id=order.customer_id,
        original_variant_id=original.id,
        replacement_variant_id=replacement.id,
        quantity=exchange_quantity,
        reason="Demo size exchange from M to XL; no price difference.",
        returned_condition="RESELLABLE",
        price_difference=0.0,
        status="Completed",
        is_demo=True,
        created_at=now - timedelta(days=1),
    )
    db.add(exchange)
    original_previous = original.stock_qty
    replacement_previous = replacement.stock_qty
    original.stock_qty += exchange_quantity
    replacement.stock_qty -= exchange_quantity
    db.add_all([
        InventoryTransaction(
            variant_id=original.id,
            change_qty=exchange_quantity,
            previous_qty=original_previous,
            new_qty=original.stock_qty,
            reason=f"Demo item returned for exchange {exchange_number}",
            reference_type="EXCHANGE_IN",
            reference_id=exchange_number,
            created_at=exchange.created_at,
        ),
        InventoryTransaction(
            variant_id=replacement.id,
            change_qty=-exchange_quantity,
            previous_qty=replacement_previous,
            new_qty=replacement.stock_qty,
            reason=f"Demo replacement issued for exchange {exchange_number}",
            reference_type="EXCHANGE_OUT",
            reference_id=exchange_number,
            created_at=exchange.created_at,
        ),
    ])
    db.flush()
    exchange.receipt_pdf_path = generate_exchange_receipt_pdf(exchange)


def seed_additional_demo_data(db: Session, settings, now) -> None:
    """Top up demo records without replacing existing catalog or business data."""
    _seed_demo_images(db, settings)
    supplier_map = _seed_demo_suppliers(db)
    _seed_supplier_offers(db, supplier_map)
    _seed_demo_orders(db, now)
    _seed_demo_quotations(db, now)
    _seed_demo_purchase_orders(db, supplier_map, now)
    _seed_demo_returns(db, now)
