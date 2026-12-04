"""Seed an isolated, realistic sample workspace for newly registered owners."""

import json
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import tenant_scope
from app.demo_samples import DEMO_IMAGE_FILES
from app.models import (
    AITaskHistory,
    BusinessOwner,
    BusinessReport,
    Category,
    Collection,
    Customer,
    ExchangeRecord,
    InventoryTransaction,
    Invoice,
    Notification,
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


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def seed_owner_demo_data(db: Session, owner: BusinessOwner) -> None:
    """Create connected demo records without replacing or mixing owner data."""
    from app.seed import DEMO_CATEGORIES, DEMO_COLLECTIONS, DEMO_PRODUCTS

    owner_prefix = f"D{owner.id:06d}"
    report_number = f"{owner_prefix}-RPT-001"

    with tenant_scope(owner.id):
        if db.query(BusinessReport).filter(BusinessReport.report_number == report_number).first():
            return

        existing_data_models = (
            Category,
            Collection,
            Product,
            ProductVariant,
            Customer,
            Supplier,
            Order,
            Quotation,
            PurchaseOrder,
            ReturnRecord,
            ExchangeRecord,
            BusinessReport,
        )
        if any(db.query(model.id).limit(1).first() for model in existing_data_models):
            return

        now = _now()
        settings = get_settings()

        categories: Dict[str, Category] = {}
        for name, slug, description in DEMO_CATEGORIES:
            category = Category(name=name, slug=slug, description=description)
            db.add(category)
            categories[slug] = category

        collections: Dict[str, Collection] = {}
        for name, season, description in DEMO_COLLECTIONS:
            collection = Collection(name=name, season=season, description=description, is_active=True)
            db.add(collection)
            collections[name] = collection
        db.flush()

        products: Dict[str, Product] = {}
        variants: Dict[Tuple[str, str, str], ProductVariant] = {}
        for product_data in DEMO_PRODUCTS:
            (
                source_prefix,
                name,
                category_slug,
                collection_name,
                retail_price,
                wholesale_price,
                purchase_cost,
                minimum_wholesale_qty,
            ) = product_data[:8]
            variant_specs = product_data[-1]
            sku_prefix = f"{owner_prefix}-{source_prefix}"
            product = Product(
                sku_prefix=sku_prefix,
                name=name,
                description=(
                    f"{name}, curated for the {collection_name} collection. "
                    "Sample catalog data; update it with your own product details."
                ),
                category_id=categories[category_slug].id,
                collection_id=collections[collection_name].id,
                retail_price=float(retail_price),
                wholesale_price=float(wholesale_price),
                purchase_cost=float(purchase_cost),
                min_wholesale_qty=minimum_wholesale_qty,
                is_active=True,
                is_demo=True,
            )
            db.add(product)
            db.flush()
            products[source_prefix] = product

            image_filename = DEMO_IMAGE_FILES[source_prefix]
            image_path = settings.uploads_dir / "products" / image_filename
            if not image_path.is_file():
                raise FileNotFoundError(f"Demo product photo is missing: {image_path}")
            db.add(ProductImage(
                product_id=product.id,
                image_url=f"/uploads/products/{image_filename}",
                is_primary=True,
            ))

            for size, color, quantity, low_threshold, target_quantity, days_since_sold in variant_specs:
                clean_size = size.replace(" ", "").upper()
                clean_color = color.replace(" ", "").upper()[:3]
                sku = f"{sku_prefix}-{clean_color}-{clean_size}"
                variant = ProductVariant(
                    product_id=product.id,
                    sku=sku,
                    size=size,
                    color=color,
                    stock_qty=quantity,
                    damaged_qty=0,
                    low_stock_threshold=low_threshold,
                    target_stock_qty=target_quantity,
                    last_sold_at=now - timedelta(days=days_since_sold),
                )
                db.add(variant)
                db.flush()
                variants[(source_prefix, size, color)] = variant
                if quantity:
                    db.add(InventoryTransaction(
                        variant_id=variant.id,
                        change_qty=quantity,
                        previous_qty=0,
                        new_qty=quantity,
                        reason="Sample opening inventory",
                        reference_type="INITIAL",
                        reference_id=sku,
                        notes="Demo opening balance. Replace with a verified stock count.",
                        created_at=now - timedelta(days=30),
                    ))

        customer_specs = [
            ("101", "Ramesh Kumar", "retail", None, "+91 90000 10101", "Banjara Hills, Hyderabad"),
            ("102", "Ananya Reddy", "retail", None, "+91 90000 10102", "Jubilee Hills, Hyderabad"),
            ("103", "Karthik Rao", "retail", None, "+91 90000 10103", "Secunderabad"),
            ("104", "Priya Sharma", "retail", None, "+91 90000 10104", "Madhapur, Hyderabad"),
            ("201", "Venkatesh Gupta", "wholesale", "Sri Garments", "+91 90000 10201", "Begum Bazar, Hyderabad"),
            ("202", "Lakshmi Narayana", "wholesale", "Lakshmi Textiles", "+91 90000 10202", "Vijayawada"),
            ("203", "Farhan Ahmed", "wholesale", "Deccan Fashion Mart", "+91 90000 10203", "Abids, Hyderabad"),
        ]
        customers: Dict[str, Customer] = {}
        for code, name, customer_type, business_name, phone, address in customer_specs:
            customer = Customer(
                customer_code=f"{owner_prefix}-CUST-{code}",
                name=name,
                phone=phone,
                email=f"{code}.{owner.id}@example.invalid",
                customer_type=customer_type,
                business_name=business_name,
                address=address,
                notes="Sample customer record for module walkthrough.",
                is_demo=True,
            )
            db.add(customer)
            customers[code] = customer
        db.flush()

        supplier_specs = [
            ("SUP-A", "Tirupur Cotton & Knitwear", "Senthil Nathan", "+91 90000 20101", "Tirupur, Tamil Nadu", 5, 4.7),
            ("SUP-B", "Surat Ethnic & Woven Textiles", "Mahesh Patel", "+91 90000 20202", "Surat, Gujarat", 4, 4.8),
            ("SUP-C", "Agra Leather & Footwear Works", "Imran Shaikh", "+91 90000 20303", "Agra, Uttar Pradesh", 8, 4.6),
        ]
        suppliers: Dict[str, Supplier] = {}
        for code, name, contact, phone, address, lead_days, rating in supplier_specs:
            supplier = Supplier(
                supplier_code=f"{owner_prefix}-{code}",
                name=name,
                contact_person=contact,
                phone=phone,
                email=f"{code.lower()}.{owner.id}@example.invalid",
                address=address,
                lead_time_days=lead_days,
                rating=rating,
                notes="Sample supplier. Replace contact and commercial terms with verified details.",
                is_demo=True,
            )
            db.add(supplier)
            suppliers[code] = supplier
        db.flush()

        supplier_offers: Dict[Tuple[str, str], float] = {}
        supplier_cost_factors = {"SUP-A": 0.98, "SUP-B": 1.03, "SUP-C": 1.06}
        specialist_categories = {"footwear", "leather-products"}
        for source_prefix, product in products.items():
            source_data = next(row for row in DEMO_PRODUCTS if row[0] == source_prefix)
            primary_supplier = "SUP-C" if source_data[2] in specialist_categories else "SUP-A"
            secondary_supplier = "SUP-B" if primary_supplier != "SUP-B" else "SUP-A"
            for supplier_code in (primary_supplier, secondary_supplier):
                unit_cost = round(product.purchase_cost * supplier_cost_factors[supplier_code], 2)
                supplier_offers[(supplier_code, source_prefix)] = unit_cost
                db.add(SupplierProduct(
                    supplier_id=suppliers[supplier_code].id,
                    product_id=product.id,
                    unit_cost=unit_cost,
                    min_order_qty=max(5, product.min_wholesale_qty),
                    lead_time_days=suppliers[supplier_code].lead_time_days,
                ))

        def variant(source_prefix: str, size: str, color: str) -> ProductVariant:
            return variants[(source_prefix, size, color)]

        order_items_by_number: Dict[int, List[OrderItem]] = {}

        def add_order(
            sequence: int,
            customer_code: str,
            order_type: str,
            status: str,
            items: List[Tuple[ProductVariant, int, float]],
            discount_percent: float,
            paid_amount: float,
            payment_methods: List[Tuple[float, str]],
            created_at: datetime,
        ) -> Order:
            subtotal = round(sum(quantity * unit_price for _, quantity, unit_price in items), 2)
            discount_amount = round(subtotal * discount_percent / 100, 2)
            total_amount = round(subtotal - discount_amount, 2)
            if paid_amount > total_amount or round(sum(amount for amount, _ in payment_methods), 2) != paid_amount:
                raise ValueError(f"Demo payment totals do not match order {sequence}.")

            payment_status = "Paid" if paid_amount == total_amount else "Partial" if paid_amount else "Unpaid"
            order_number = f"{owner_prefix}-ORD-{sequence:03d}"
            order = Order(
                order_number=order_number,
                customer_id=customers[customer_code].id,
                order_type=order_type,
                status=status,
                subtotal=subtotal,
                discount_percent=discount_percent,
                discount_amount=discount_amount,
                total_amount=total_amount,
                paid_amount=paid_amount,
                payment_status=payment_status,
                payment_due_date=created_at + timedelta(days=14) if paid_amount < total_amount else None,
                notes="Sample order for exploring order and billing workflows.",
                is_demo=True,
                created_at=created_at,
                updated_at=created_at,
            )
            db.add(order)
            db.flush()

            order_items: List[OrderItem] = []
            for item_variant, quantity, unit_price in items:
                item_product = item_variant.product
                line_total = round(quantity * unit_price, 2)
                order_item = OrderItem(
                    order_id=order.id,
                    variant_id=item_variant.id,
                    product_name=item_product.name,
                    size=item_variant.size,
                    color=item_variant.color,
                    sku=item_variant.sku,
                    quantity=quantity,
                    unit_price=unit_price,
                    unit_cost=item_product.purchase_cost,
                    line_total=line_total,
                )
                db.add(order_item)
                order_items.append(order_item)

                if status == "Completed":
                    if item_variant.stock_qty < quantity:
                        raise ValueError(f"Sample order {order_number} exceeds available stock for {item_variant.sku}.")
                    previous_quantity = item_variant.stock_qty
                    item_variant.stock_qty -= quantity
                    item_variant.last_sold_at = created_at
                    db.add(InventoryTransaction(
                        variant_id=item_variant.id,
                        change_qty=-quantity,
                        previous_qty=previous_quantity,
                        new_qty=item_variant.stock_qty,
                        reason=f"Sample completed order {order_number}",
                        reference_type="ORDER",
                        reference_id=order_number,
                        notes="Sample sale stock movement.",
                        created_at=created_at,
                    ))

            db.add(Invoice(
                invoice_number=f"{owner_prefix}-INV-{sequence:03d}",
                order_id=order.id,
                customer_id=customers[customer_code].id,
                total_amount=total_amount,
                paid_amount=paid_amount,
                balance_due=round(total_amount - paid_amount, 2),
                issued_at=created_at,
            ))
            for payment_index, (amount, method) in enumerate(payment_methods, start=1):
                db.add(Payment(
                    payment_number=f"{owner_prefix}-PAY-{sequence:03d}-{payment_index:02d}",
                    order_id=order.id,
                    customer_id=customers[customer_code].id,
                    amount=amount,
                    payment_method=method,
                    reference_note="Sample payment record.",
                    recorded_at=created_at,
                ))
            db.flush()
            order_items_by_number[sequence] = order_items
            return order

        shirt_m = variant("RK-MCS", "M", "Blue")
        socks_black = variant("RK-CSK", "Free Size", "Black")
        belt_34 = variant("RK-LBT", "34", "Chestnut")
        order_one_time = now - timedelta(hours=4)
        order_one = add_order(
            1,
            "102",
            "retail",
            "Completed",
            [
                (shirt_m, 2, products["RK-MCS"].retail_price),
                (socks_black, 3, products["RK-CSK"].retail_price),
                (belt_34, 1, products["RK-LBT"].retail_price),
            ],
            0.0,
            3494.0,
            [(3494.0, "UPI")],
            order_one_time,
        )
        formal_m = variant("RK-FMS", "M", "White")
        add_order(
            2,
            "201",
            "wholesale",
            "Completed",
            [(formal_m, 20, products["RK-FMS"].wholesale_price)],
            5.0,
            3000.0,
            [(1500.0, "NEFT"), (1500.0, "UPI")],
            now - timedelta(days=3),
        )
        polo_m = variant("RK-POL", "M", "Navy")
        add_order(
            3,
            "202",
            "wholesale",
            "Processing",
            [(polo_m, 10, products["RK-POL"].wholesale_price)],
            0.0,
            2000.0,
            [(2000.0, "Bank Transfer")],
            now - timedelta(days=2),
        )
        add_order(
            4,
            "103",
            "retail",
            "Pending",
            [(variant("RK-SFJ", "32", "Indigo"), 2, products["RK-SFJ"].retail_price)],
            0.0,
            0.0,
            [],
            now - timedelta(hours=1),
        )

        return_variant = order_items_by_number[1][0].variant
        return_time = now - timedelta(hours=2)
        previous_quantity = return_variant.stock_qty
        return_variant.stock_qty += 1
        db.add(ReturnRecord(
            return_number=f"{owner_prefix}-RET-001",
            order_id=order_one.id,
            customer_id=order_one.customer_id,
            variant_id=return_variant.id,
            quantity=1,
            reason="Sample return: size did not fit.",
            condition="RESELLABLE",
            refund_amount=products["RK-MCS"].retail_price,
            refund_status="Recorded",
            status="Completed",
            is_demo=True,
            created_at=return_time,
        ))
        db.add(InventoryTransaction(
            variant_id=return_variant.id,
            change_qty=1,
            previous_qty=previous_quantity,
            new_qty=return_variant.stock_qty,
            reason="Sample customer return",
            reference_type="RETURN",
            reference_id=f"{owner_prefix}-RET-001",
            notes="Sample resellable return restored to available stock.",
            created_at=return_time,
        ))

        replacement_variant = variant("RK-MCS", "M", "Blue")
        exchanged_variant = variant("RK-MCS", "L", "Blue")
        previous_original = replacement_variant.stock_qty
        previous_replacement = exchanged_variant.stock_qty
        replacement_variant.stock_qty += 1
        exchanged_variant.stock_qty -= 1
        exchange_number = f"{owner_prefix}-EXC-001"
        db.add(ExchangeRecord(
            exchange_number=exchange_number,
            order_id=order_one.id,
            customer_id=order_one.customer_id,
            original_variant_id=replacement_variant.id,
            replacement_variant_id=exchanged_variant.id,
            quantity=1,
            reason="Sample exchange: customer requested another size.",
            returned_condition="RESELLABLE",
            price_difference=0.0,
            status="Completed",
            is_demo=True,
            created_at=return_time,
        ))
        db.add_all([
            InventoryTransaction(
                variant_id=replacement_variant.id,
                change_qty=1,
                previous_qty=previous_original,
                new_qty=replacement_variant.stock_qty,
                reason="Sample exchange return",
                reference_type="EXCHANGE",
                reference_id=exchange_number,
                notes="Sample resellable item returned to stock.",
                created_at=return_time,
            ),
            InventoryTransaction(
                variant_id=exchanged_variant.id,
                change_qty=-1,
                previous_qty=previous_replacement,
                new_qty=exchanged_variant.stock_qty,
                reason="Sample exchange replacement",
                reference_type="EXCHANGE",
                reference_id=exchange_number,
                notes="Sample replacement item issued.",
                created_at=return_time,
            ),
        ])

        quotation_specs = [
            ("202", "RK-MCS", "M", "Blue", 15, 0.0),
            ("201", "RK-FMS", "M", "White", 25, 5.0),
            ("203", "RK-EAS", "L", "Maroon", 12, 0.0),
            ("203", "RK-LLF", "UK 8", "Mocha", 6, 0.0),
        ]
        for sequence, (customer_code, source_prefix, size, color, quantity, discount_percent) in enumerate(quotation_specs, start=1):
            quote_variant = variant(source_prefix, size, color)
            quote_product = products[source_prefix]
            unit_price = quote_product.wholesale_price
            subtotal = round(unit_price * quantity, 2)
            discount_amount = round(subtotal * discount_percent / 100, 2)
            has_stock_warning = quantity > quote_variant.stock_qty
            quotation = Quotation(
                quotation_number=f"{owner_prefix}-QUO-{sequence:03d}",
                customer_id=customers[customer_code].id,
                order_type="wholesale",
                status="Confirmed",
                subtotal=subtotal,
                discount_percent=discount_percent,
                discount_amount=discount_amount,
                total_amount=round(subtotal - discount_amount, 2),
                has_stock_warning=has_stock_warning,
                stock_warning_notes=(
                    f"Requested {quantity} units; {quote_variant.stock_qty} are currently available."
                    if has_stock_warning else None
                ),
                valid_until=now + timedelta(days=14),
                notes="Sample wholesale quotation. Availability is a snapshot at creation.",
                is_demo=True,
                created_at=now - timedelta(days=1),
                updated_at=now - timedelta(days=1),
            )
            db.add(quotation)
            db.flush()
            db.add(QuotationItem(
                quotation_id=quotation.id,
                variant_id=quote_variant.id,
                product_name=quote_product.name,
                size=quote_variant.size,
                color=quote_variant.color,
                sku=quote_variant.sku,
                quantity=quantity,
                available_at_quote=quote_variant.stock_qty,
                unit_price=unit_price,
                line_total=subtotal,
            ))

        purchase_order_specs = [
            ("SUP-A", "RK-MCS", "XL", "Blue", 25, -3),
            ("SUP-A", "RK-FMS", "XL", "White", 15, 5),
            ("SUP-C", "RK-LBT", "34", "Chestnut", 10, 8),
            ("SUP-C", "RK-HLT", "Standard", "Onyx", 5, 2),
        ]
        for sequence, (supplier_code, source_prefix, size, color, quantity, delivery_days) in enumerate(purchase_order_specs, start=1):
            po_variant = variant(source_prefix, size, color)
            unit_cost = supplier_offers[(supplier_code, source_prefix)]
            po_number = f"{owner_prefix}-PO-{sequence:03d}"
            purchase_order = PurchaseOrder(
                po_number=po_number,
                supplier_id=suppliers[supplier_code].id,
                status="Pending",
                total_amount=round(unit_cost * quantity, 2),
                expected_delivery_date=now + timedelta(days=delivery_days),
                notes="Sample purchase order. Inventory changes only after stock is received.",
                is_demo=True,
                created_at=now - timedelta(days=1),
                updated_at=now - timedelta(days=1),
            )
            db.add(purchase_order)
            db.flush()
            db.add(PurchaseOrderItem(
                po_id=purchase_order.id,
                variant_id=po_variant.id,
                product_name=po_variant.product.name,
                size=po_variant.size,
                color=po_variant.color,
                sku=po_variant.sku,
                ordered_qty=quantity,
                received_qty=0,
                unit_cost=unit_cost,
                line_total=round(unit_cost * quantity, 2),
            ))

        low_variant = min(
            (item for item in variants.values() if item.stock_qty <= item.low_stock_threshold),
            key=lambda item: item.stock_qty,
        )
        low_product = low_variant.product
        db.add(Notification(
            alert_key=f"demo:{owner.id}:low-stock",
            category="INVENTORY",
            severity="critical" if low_variant.stock_qty == 0 else "warning",
            title=f"Sample alert: {low_product.name} stock is low",
            message=(
                f"{low_product.name} ({low_variant.size}, {low_variant.color}) has "
                f"{low_variant.stock_qty} available units. This sample alert is based on the seeded inventory."
            ),
            suggested_action_label="Review Inventory",
            suggested_action_prompt="Review the low-stock variants and prepare a restock plan.",
            created_at=now,
            updated_at=now,
        ))
        overdue_po = db.query(PurchaseOrder).filter(
            PurchaseOrder.po_number == f"{owner_prefix}-PO-001"
        ).one()
        db.add(Notification(
            alert_key=f"demo:{owner.id}:overdue-po",
            category="SUPPLIER",
            severity="warning",
            title=f"Sample alert: {overdue_po.po_number} is overdue",
            message=f"{suppliers['SUP-A'].name} has not completed this sample purchase order.",
            suggested_action_label="Review Purchase Order",
            suggested_action_prompt="Review overdue supplier purchase orders.",
            created_at=now,
            updated_at=now,
        ))
        db.add(Notification(
            alert_key=f"demo:{owner.id}:outstanding-payment",
            category="PAYMENT",
            severity="info",
            title="Sample alert: customer balance outstanding",
            message=f"{customers['201'].name} has a sample invoice balance of Rs. 10,680.00.",
            suggested_action_label="Review Payments",
            suggested_action_prompt="Review outstanding customer payments.",
            created_at=now,
            updated_at=now,
        ))

        db.add(AITaskHistory(
            task_code=f"{owner_prefix}-ACT-001",
            instruction="DEMO DATA: initialized a sample workspace for module walkthrough.",
            category="MONITORING",
            tools_executed_json=json.dumps(["initialize_demo_workspace"]),
            affected_records_json=json.dumps([
                f"{len(products)} sample products",
                f"{len(variants)} sample variants",
                "Sample orders, quotations, purchase orders, returns, exchanges, and alerts",
            ]),
            approval_status="NOT_REQUIRED",
            execution_status="Completed",
            result_summary="Sample records are clearly labeled and belong only to this owner.",
            is_automatic=False,
            created_at=now,
            completed_at=now,
        ))

        db.flush()
        from app.services.monitoring_service import generate_recommendations, get_sales_summary, get_unsold_stock

        summary = get_sales_summary(db, period="today")
        unsold = get_unsold_stock(db)
        db.add(BusinessReport(
            report_number=report_number,
            report_type="DAILY",
            title=f"Sample Daily Business Report - {owner.business_name}",
            summary_json=json.dumps({
                "sample_data": True,
                **summary,
                "recommendations": generate_recommendations(db),
                "unsold_count": unsold["count"],
            }),
            generated_by="DEMO SAMPLE",
            created_at=now,
        ))
        db.flush()
