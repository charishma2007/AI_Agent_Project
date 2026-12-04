"""Idempotent realistic demonstration data seeder for RK Fashion World."""

from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.config import get_settings
from app.database import assign_unowned_tenant_records, tenant_scope
from app.demo_samples import DEMO_IMAGE_FILES, seed_additional_demo_data
from app.models import (
    AITaskHistory,
    BusinessOwner,
    BusinessSettings,
    Category,
    Collection,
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
    ScheduledTask,
    Supplier,
    SupplierProduct,
)
from app.pdf_service import generate_invoice_pdf, generate_purchase_order_pdf, generate_quotation_pdf


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


DEMO_CATEGORIES = [
    ("Men's Clothing", "mens-clothing", "Shirts, trousers, denim, and ethnic wear for men"),
    ("Women's Clothing", "womens-clothing", "Tunics, kurtis, anarkali sets, sarees, and fusion wear"),
    ("Kids' Clothing", "kids-clothing", "Festive and everyday apparel for children"),
    ("Hosiery", "hosiery", "Cotton socks, innerwear, and essentials"),
    ("Fashion Accessories", "fashion-accessories", "Stoles, scarves, and lifestyle accessories"),
    ("Footwear", "footwear", "Casual sneakers and handcrafted leather loafers"),
    ("Leather Products", "leather-products", "Genuine leather belts, wallets, and totes"),
]

DEMO_COLLECTIONS = [
    ("Heritage Cotton Edit", "All Season", "Breathable Indian cotton essentials for everyday luxury"),
    ("Royal Festive Couture", "Festive 2026", "Embroidered ethnic sets and celebration silhouettes"),
    ("Urban Tailored", "Spring / Summer", "Smart casuals, chinos, and tailored formals"),
    ("Artisan Leather & Craft", "Signature", "Handcrafted accessories and footwear"),
]

# (sku_prefix, name, cat_slug, col_name, retail, wholesale, cost, moq, garment_type, hex_color, variants)
# variants: list of (size, color, stock_qty, low_thresh, target_qty, days_since_sold)
DEMO_PRODUCTS = [
    ("RK-MCS", "Blue Cotton Casual Shirt", "mens-clothing", "Heritage Cotton Edit", 799, 450, 300, 10, "shirt", "#355C8A", [
        ("M", "Blue", 18, 8, 30, 2),
        ("L", "Blue", 14, 8, 30, 1),
        ("XL", "Blue", 5, 8, 22, 3),  # Low stock: 5 units, recommended 17
    ]),
    ("RK-FMS", "Classic White Formal Shirt", "mens-clothing", "Urban Tailored", 1199, 720, 480, 10, "shirt", "#F5F3EE", [
        ("M", "White", 26, 8, 35, 4),
        ("L", "White", 22, 8, 35, 2),
        ("XL", "White", 4, 8, 25, 5),  # Low stock
    ]),
    ("RK-OVT", "Oversized Charcoal T-Shirt", "mens-clothing", "Urban Tailored", 699, 390, 240, 15, "tshirt", "#36393F", [
        ("M", "Charcoal", 24, 10, 40, 1),
        ("L", "Charcoal", 30, 10, 40, 2),
        ("XL", "Charcoal", 0, 10, 25, 18),  # Out of stock
    ]),
    ("RK-POL", "Navy Pique Polo T-Shirt", "mens-clothing", "Urban Tailored", 899, 520, 340, 12, "tshirt", "#14213D", [
        ("M", "Navy", 16, 8, 30, 6),
        ("L", "Navy", 6, 8, 25, 4),  # Low stock
        ("XL", "Navy", 19, 8, 30, 7),
    ]),
    ("RK-SFJ", "Indigo Slim Fit Jeans", "mens-clothing", "Urban Tailored", 1599, 980, 650, 10, "pants", "#2B3D5B", [
        ("30", "Indigo", 20, 8, 30, 3),
        ("32", "Indigo", 25, 8, 35, 1),
        ("34", "Indigo", 7, 8, 25, 5),  # Low stock
    ]),
    ("RK-CRG", "Olive Utility Cargo Pants", "mens-clothing", "Urban Tailored", 1499, 920, 600, 10, "pants", "#5B6345", [
        ("30", "Olive", 15, 6, 25, 105),  # Unsold > 90 days
        ("32", "Olive", 18, 6, 25, 112),  # Unsold > 90 days
    ]),
    ("RK-LMS", "Linen Mandarin Collar Shirt", "mens-clothing", "Heritage Cotton Edit", 1399, 850, 560, 10, "shirt", "#D8CAB8", [
        ("M", "Sand", 14, 6, 25, 8),
        ("L", "Sand", 11, 6, 25, 6),
        ("XL", "Sand", 12, 6, 25, 9),
    ]),
    ("RK-WPT", "Women's Printed Tunic", "womens-clothing", "Heritage Cotton Edit", 999, 580, 380, 10, "tunic", "#FAF9F6", [
        ("M", "Ivory", 12, 8, 25, 4),
        ("L", "Ivory", 0, 8, 25, 14),  # Out of stock — matches Example 1
        ("XL", "Ivory", 9, 8, 25, 7),
    ]),
    ("RK-EAS", "Embroidered Anarkali Set", "womens-clothing", "Royal Festive Couture", 2499, 1450, 980, 10, "anarkali", "#8A243B", [
        ("M", "Maroon", 10, 6, 25, 5),
        ("L", "Maroon", 26, 8, 40, 2),  # 26 units — matches Wholesale Quotation Example
        ("XL", "Maroon", 14, 6, 25, 6),
    ]),
    ("RK-WKT", "Mustard Cotton Kurti", "womens-clothing", "Heritage Cotton Edit", 849, 490, 310, 12, "tunic", "#C99A3B", [
        ("S", "Mustard", 22, 8, 30, 3),
        ("M", "Mustard", 28, 8, 35, 2),
        ("L", "Mustard", 4, 8, 25, 4),  # Low stock
    ]),
    ("RK-KPW", "Kids' Festive Party Wear", "kids-clothing", "Royal Festive Couture", 1299, 780, 510, 10, "anarkali", "#D69F7E", [
        ("4-5Y", "Peach", 15, 6, 25, 10),
        ("6-7Y", "Peach", 12, 6, 25, 98),  # Unsold > 90 days
        ("8-9Y", "Peach", 5, 6, 20, 12),  # Low stock
    ]),
    ("RK-CSK", "Combed Cotton Socks (Pack of 3)", "hosiery", "Heritage Cotton Edit", 299, 165, 95, 20, "socks", "#222222", [
        ("Free Size", "Black", 65, 20, 90, 1),
        ("Free Size", "Navy", 48, 20, 80, 2),
    ]),
    ("RK-LBT", "Full-Grain Leather Belt", "leather-products", "Artisan Leather & Craft", 999, 550, 340, 10, "belt", "#4A2E1B", [
        ("34", "Chestnut", 20, 6, 30, 5),
        ("36", "Chestnut", 18, 6, 30, 7),
    ]),
    ("RK-LWL", "Handcrafted Leather Bi-Fold Wallet", "leather-products", "Artisan Leather & Craft", 1199, 680, 410, 10, "wallet", "#3B2618", [
        ("Standard", "Espresso", 24, 8, 35, 4),
        ("Standard", "Tan", 11, 8, 25, 102),  # Unsold > 90 days
    ]),
    ("RK-SFS", "Kanjivaram Inspired Silk Saree", "womens-clothing", "Royal Festive Couture", 4299, 2750, 1850, 5, "anarkali", "#B8860B", [
        ("Free Size", "Antique Gold", 12, 4, 18, 6),
        ("Free Size", "Crimson", 9, 4, 15, 8),
    ]),
    ("RK-DMJ", "Washed Indigo Denim Jacket", "mens-clothing", "Urban Tailored", 2199, 1380, 920, 8, "shirt", "#3D557A", [
        ("M", "Washed Blue", 11, 5, 20, 118),  # Unsold > 90 days
        ("L", "Washed Blue", 9, 5, 20, 15),
    ]),
    ("RK-CHN", "Tailored Beige Chino Trousers", "mens-clothing", "Urban Tailored", 1399, 860, 560, 10, "pants", "#CBBBA0", [
        ("32", "Beige", 22, 8, 30, 3),
        ("34", "Beige", 16, 8, 30, 5),
    ]),
    ("RK-PLZ", "Floral Rayon Palazzo Set", "womens-clothing", "Heritage Cotton Edit", 1499, 910, 610, 10, "tunic", "#487A7B", [
        ("M", "Teal", 16, 6, 25, 7),
        ("L", "Teal", 14, 6, 25, 8),
    ]),
    ("RK-KCK", "Kids' Cotton Kurta Pajama Set", "kids-clothing", "Royal Festive Couture", 999, 590, 380, 10, "tunic", "#E5D3B3", [
        ("4-5Y", "Cream", 18, 6, 25, 6),
        ("6-7Y", "Cream", 14, 6, 25, 9),
    ]),
    ("RK-LLF", "Suede Penny Loafers", "footwear", "Artisan Leather & Craft", 2499, 1550, 1020, 6, "shoes", "#5C4033", [
        ("UK 8", "Mocha", 10, 4, 15, 11),
        ("UK 9", "Mocha", 8, 4, 15, 14),
    ]),
    ("RK-CSN", "Minimal Ivory Canvas Sneakers", "footwear", "Urban Tailored", 1799, 1120, 740, 8, "shoes", "#EAE6DF", [
        ("UK 8", "Ivory", 14, 5, 20, 5),
        ("UK 9", "Ivory", 3, 5, 18, 6),  # Low stock
    ]),
    ("RK-WST", "Kashmiri Motif Woollen Stole", "fashion-accessories", "Royal Festive Couture", 1299, 760, 490, 10, "tunic", "#7C3F4B", [
        ("Free Size", "Wine", 19, 6, 25, 96),  # Unsold > 90 days
    ]),
    ("RK-ASK", "Breathable Sports Ankle Socks", "hosiery", "Urban Tailored", 249, 135, 75, 25, "socks", "#D9D9D9", [
        ("Free Size", "Heather Grey", 55, 20, 80, 2),
    ]),
    ("RK-HLT", "Structured Leather Tote Bag", "leather-products", "Artisan Leather & Craft", 3299, 2100, 1420, 5, "bag", "#2A2421", [
        ("Standard", "Onyx", 8, 4, 15, 12),
    ]),
    ("RK-ENJ", "Jacquard Silk Nehru Jacket", "mens-clothing", "Royal Festive Couture", 2299, 1420, 940, 8, "shirt", "#1B2A4A", [
        ("M", "Royal Navy", 13, 5, 20, 7),
        ("L", "Royal Navy", 10, 5, 20, 8),
    ]),
]


def seed_database(db: Session) -> None:
    """Seed the original owner while keeping existing data assigned to that owner."""
    settings = get_settings()
    owner = db.query(BusinessOwner).filter(BusinessOwner.role == "owner").order_by(BusinessOwner.id).first()
    if not owner:
        owner = BusinessOwner(
            username=settings.demo_owner_username,
            email=settings.demo_owner_email,
            full_name="Rajeshwari & Karthik (RK Fashion World)",
            business_name="RK Fashion World",
            password_hash=hash_password(settings.demo_owner_password),
            role="owner",
            is_email_verified=True,
        )
        db.add(owner)
    db.flush()
    owner.owner_code = owner.owner_code or f"OWN-{owner.id:08d}"
    owner.business_id = owner.business_id or f"BIZ-{owner.id:08d}"
    db.flush()

    with tenant_scope(owner.id):
        assign_unowned_tenant_records(db, owner.id)
        _seed_owner_business_data(db, settings, owner)


def _seed_owner_business_data(db: Session, settings, owner: BusinessOwner) -> None:
    """Create the legacy demo dataset only for its original business owner."""
    # 2. Business Settings
    biz_settings = db.query(BusinessSettings).first()
    if not biz_settings:
        biz_settings = BusinessSettings(
            business_name=owner.business_name,
            tagline="You Command. AI Executes.",
            mode="retail",
            currency="INR",
            default_low_stock_threshold=10,
            default_target_stock=30,
            wholesale_tier1_qty=25,
            wholesale_tier1_discount=5.0,
            wholesale_tier2_qty=75,
            wholesale_tier2_discount=10.0,
            default_moq=10,
            return_window_days=14,
            exchange_window_days=14,
            unsold_days_threshold=90,
            daily_report_hour=20,
            daily_report_minute=0,
            language="en",
            theme="light",
            notifications_enabled=True,
        )
        db.add(biz_settings)

    db.flush()

    # Preserve an existing catalog while adding only missing demo records.
    if db.query(Product).count() > 0:
        seed_additional_demo_data(db, settings, _now())
        db.commit()
        return

    # 3. Categories
    cat_map = {}
    for name, slug, desc in DEMO_CATEGORIES:
        cat = Category(name=name, slug=slug, description=desc)
        db.add(cat)
        db.flush()
        cat_map[slug] = cat

    # 4. Collections
    col_map = {}
    for name, season, desc in DEMO_COLLECTIONS:
        col = Collection(name=name, season=season, description=desc, is_active=True)
        db.add(col)
        db.flush()
        col_map[name] = col

    now = _now()
    variant_lookup = {}
    product_lookup = {}

    # 5. Products, Images, Variants, Initial Inventory Transactions
    for prefix, name, cat_slug, col_name, retail, wholesale, cost, moq, _garment_type, _hex_color, variants in DEMO_PRODUCTS:
        product = Product(
            sku_prefix=prefix,
            name=name,
            description=f"Demo item: {name} crafted for RK Fashion World's {col_name} collection.",
            category_id=cat_map[cat_slug].id,
            collection_id=col_map[col_name].id,
            retail_price=float(retail),
            wholesale_price=float(wholesale),
            purchase_cost=float(cost),
            min_wholesale_qty=moq,
            is_active=True,
            is_demo=True,
        )
        db.add(product)
        db.flush()
        product_lookup[prefix] = product

        image_filename = DEMO_IMAGE_FILES[prefix]
        image_path = settings.uploads_dir / "products" / image_filename
        if not image_path.is_file():
            raise FileNotFoundError(f"Demo product photo is missing: {image_path}")
        img_url = f"/uploads/products/{image_filename}"
        db.add(ProductImage(product_id=product.id, image_url=img_url, is_primary=True))

        for size, color, qty, low_t, target_q, days_sold in variants:
            clean_size = size.replace(" ", "").upper()
            clean_color = color.replace(" ", "").upper()[:3]
            sku = f"{prefix}-{clean_color}-{clean_size}"
            variant = ProductVariant(
                product_id=product.id,
                sku=sku,
                size=size,
                color=color,
                stock_qty=qty,
                damaged_qty=0,
                low_stock_threshold=low_t,
                target_stock_qty=target_q,
                last_sold_at=now - timedelta(days=days_sold),
            )
            db.add(variant)
            db.flush()
            variant_lookup[sku] = variant
            if qty > 0:
                db.add(
                    InventoryTransaction(
                        variant_id=variant.id,
                        change_qty=qty,
                        previous_qty=0,
                        new_qty=qty,
                        reason="Initial demo inventory seed",
                        reference_type="INITIAL",
                        reference_id=sku,
                        notes="Demonstration dataset opening balance",
                        created_at=now - timedelta(days=30),
                    )
                )

    # 6. Internal Customers (Retail & Wholesale)
    customers_data = [
        ("CUST-101", "Ramesh Kumar", "+91-98480-11223", "ramesh.demo@example.com", "retail", None, "Banjara Hills, Hyderabad"),
        ("CUST-102", "Ananya Reddy", "+91-98491-22334", "ananya.demo@example.com", "retail", None, "Jubilee Hills, Hyderabad"),
        ("CUST-103", "Karthik Rao", "+91-99890-33445", "karthik.demo@example.com", "retail", None, "Secunderabad"),
        ("CUST-104", "Priya Sharma", "+91-97012-44556", "priya.demo@example.com", "retail", None, "Madhapur, Hyderabad"),
        ("CUST-201", "Venkatesh Gupta", "+91-98481-55667", "orders@srigarments.demo", "wholesale", "Sri Garments", "Begum Bazar, Hyderabad"),
        ("CUST-202", "Lakshmi Narayana", "+91-94401-66778", "buy@lakshmitextiles.demo", "wholesale", "Lakshmi Textiles & Wholesale", "Vijayawada"),
        ("CUST-203", "Farhan Ahmed", "+91-98850-77889", "procure@deccanfashion.demo", "wholesale", "Deccan Fashion Mart", "Abids, Hyderabad"),
    ]
    cust_map = {}
    for code, name, phone, email, ctype, bname, addr in customers_data:
        c = Customer(
            customer_code=code,
            name=name,
            phone=phone,
            email=email,
            customer_type=ctype,
            business_name=bname,
            address=addr,
            notes="Demonstration customer record",
            is_demo=True,
        )
        db.add(c)
        db.flush()
        cust_map[code] = c

    # 7. Suppliers & Supplier Products
    sup_a = Supplier(
        supplier_code="SUP-A",
        name="Supplier A - Tirupur Cotton Mills",
        contact_person="Senthil Nathan",
        phone="+91-98422-10101",
        email="sales@tirupurmills.demo",
        address="Avinashi Road, Tirupur, Tamil Nadu",
        lead_time_days=5,
        rating=4.6,
        notes="Demo supplier for cotton shirts and knitwear",
        is_demo=True,
    )
    sup_b = Supplier(
        supplier_code="SUP-B",
        name="Supplier B - Surat Textile Hub",
        contact_person="Mahesh Patel",
        phone="+91-98251-20202",
        email="dispatch@surattextile.demo",
        address="Ring Road, Surat, Gujarat",
        lead_time_days=4,
        rating=4.8,
        notes="Demo competitive bulk supplier for shirts, tunics, and ethnic wear",
        is_demo=True,
    )
    sup_c = Supplier(
        supplier_code="SUP-C",
        name="Supplier C - Bengaluru Apparel Co.",
        contact_person="Deepak Hegde",
        phone="+91-98450-30303",
        email="orders@blrapparel.demo",
        address="Peenya Industrial Area, Bengaluru",
        lead_time_days=6,
        rating=4.3,
        notes="Demo supplier for formal wear, denim, and accessories",
        is_demo=True,
    )
    db.add_all([sup_a, sup_b, sup_c])
    db.flush()

    # Map supplier prices for key products (matches Supplier Comparison example: A=300, B=280, C=320 for Blue Cotton Shirt)
    blue_shirt = product_lookup["RK-MCS"]
    db.add_all([
        SupplierProduct(supplier_id=sup_a.id, product_id=blue_shirt.id, unit_cost=300, min_order_qty=20, lead_time_days=5),
        SupplierProduct(supplier_id=sup_b.id, product_id=blue_shirt.id, unit_cost=280, min_order_qty=25, lead_time_days=4),
        SupplierProduct(supplier_id=sup_c.id, product_id=blue_shirt.id, unit_cost=320, min_order_qty=15, lead_time_days=6),
    ])

    for prefix, prod in product_lookup.items():
        if prefix == "RK-MCS":
            continue
        db.add(SupplierProduct(supplier_id=sup_b.id, product_id=prod.id, unit_cost=prod.purchase_cost, min_order_qty=10, lead_time_days=4))
        db.add(SupplierProduct(supplier_id=sup_a.id, product_id=prod.id, unit_cost=round(prod.purchase_cost * 1.05, 2), min_order_qty=15, lead_time_days=5))

    # 8. Orders, Invoices, Payments (including ORD-1025 for Ramesh with L Blue Cotton Shirt & pending balance)
    # ORD-1025: Ramesh bought 2x L Blue Cotton Shirt + 4x Classic White Formal Shirt + 2x Leather Belt = 799*2 + 1199*4 + 999*2 = 8392
    l_blue = variant_lookup["RK-MCS-BLU-L"]
    m_white = variant_lookup["RK-FMS-WHI-M"]
    belt_34 = variant_lookup["RK-LBT-CHE-34"]
    ord_1025 = Order(
        order_number="ORD-1025",
        customer_id=cust_map["CUST-101"].id,
        order_type="retail",
        status="Confirmed",
        subtotal=8392.0,
        discount_percent=0.0,
        discount_amount=0.0,
        total_amount=8392.0,
        paid_amount=2000.0,
        payment_status="Partial",
        payment_due_date=now - timedelta(days=2),
        notes="Demo retail order with partial payment and L-size blue cotton shirt",
        is_demo=True,
        created_at=now - timedelta(days=4),
    )
    db.add(ord_1025)
    db.flush()
    db.add_all([
        OrderItem(order_id=ord_1025.id, variant_id=l_blue.id, product_name=l_blue.product.name, size=l_blue.size, color=l_blue.color, sku=l_blue.sku, quantity=2, unit_price=799.0, unit_cost=300.0, line_total=1598.0),
        OrderItem(order_id=ord_1025.id, variant_id=m_white.id, product_name=m_white.product.name, size=m_white.size, color=m_white.color, sku=m_white.sku, quantity=4, unit_price=1199.0, unit_cost=480.0, line_total=4796.0),
        OrderItem(order_id=ord_1025.id, variant_id=belt_34.id, product_name=belt_34.product.name, size=belt_34.size, color=belt_34.color, sku=belt_34.sku, quantity=2, unit_price=999.0, unit_cost=340.0, line_total=1998.0),
    ])
    db.flush()
    inv_1025 = Invoice(
        invoice_number="INV-1025",
        order_id=ord_1025.id,
        customer_id=ord_1025.customer_id,
        total_amount=8392.0,
        paid_amount=2000.0,
        balance_due=6392.0,
        issued_at=now - timedelta(days=4),
    )
    db.add(inv_1025)
    db.add(Payment(
        payment_number="PAY-1001",
        order_id=ord_1025.id,
        customer_id=ord_1025.customer_id,
        amount=2000.0,
        payment_method="UPI",
        reference_note="Initial advance payment",
        recorded_at=now - timedelta(days=4),
    ))
    db.flush()
    inv_1025.pdf_path = generate_invoice_pdf(inv_1025)

    # ORD-1026: Today's completed retail order (Ananya)
    anarkali_m = variant_lookup["RK-EAS-MAR-M"]
    kurti_m = variant_lookup["RK-WKT-MUS-M"]
    ord_1026 = Order(
        order_number="ORD-1026",
        customer_id=cust_map["CUST-102"].id,
        order_type="retail",
        status="Completed",
        subtotal=3348.0,
        discount_percent=0.0,
        discount_amount=0.0,
        total_amount=3348.0,
        paid_amount=3348.0,
        payment_status="Paid",
        notes="Demo completed festive retail order",
        is_demo=True,
        created_at=now - timedelta(hours=3),
    )
    db.add(ord_1026)
    db.flush()
    db.add_all([
        OrderItem(order_id=ord_1026.id, variant_id=anarkali_m.id, product_name=anarkali_m.product.name, size=anarkali_m.size, color=anarkali_m.color, sku=anarkali_m.sku, quantity=1, unit_price=2499.0, unit_cost=980.0, line_total=2499.0),
        OrderItem(order_id=ord_1026.id, variant_id=kurti_m.id, product_name=kurti_m.product.name, size=kurti_m.size, color=kurti_m.color, sku=kurti_m.sku, quantity=1, unit_price=849.0, unit_cost=310.0, line_total=849.0),
    ])
    db.flush()
    inv_1026 = Invoice(
        invoice_number="INV-1026",
        order_id=ord_1026.id,
        customer_id=ord_1026.customer_id,
        total_amount=3348.0,
        paid_amount=3348.0,
        balance_due=0.0,
        issued_at=now - timedelta(hours=3),
    )
    db.add(inv_1026)
    db.add(Payment(
        payment_number="PAY-1002",
        order_id=ord_1026.id,
        customer_id=ord_1026.customer_id,
        amount=3348.0,
        payment_method="Card",
        reference_note="Full settlement at counter",
        recorded_at=now - timedelta(hours=3),
    ))
    db.flush()
    inv_1026.pdf_path = generate_invoice_pdf(inv_1026)

    # ORD-1027: Wholesale Pending Order (Lakshmi Textiles) with outstanding payment
    polo_m = variant_lookup["RK-POL-NAV-M"]
    ord_1027 = Order(
        order_number="ORD-1027",
        customer_id=cust_map["CUST-202"].id,
        order_type="wholesale",
        status="Processing",
        subtotal=15600.0,
        discount_percent=5.0,
        discount_amount=780.0,
        total_amount=14820.0,
        paid_amount=5000.0,
        payment_status="Partial",
        payment_due_date=now - timedelta(days=1),
        notes="Demo wholesale bulk order",
        is_demo=True,
        created_at=now - timedelta(days=2),
    )
    db.add(ord_1027)
    db.flush()
    db.add(OrderItem(
        order_id=ord_1027.id,
        variant_id=polo_m.id,
        product_name=polo_m.product.name,
        size=polo_m.size,
        color=polo_m.color,
        sku=polo_m.sku,
        quantity=30,
        unit_price=520.0,
        unit_cost=340.0,
        line_total=15600.0,
    ))
    db.flush()
    inv_1027 = Invoice(
        invoice_number="INV-1027",
        order_id=ord_1027.id,
        customer_id=ord_1027.customer_id,
        total_amount=14820.0,
        paid_amount=5000.0,
        balance_due=9820.0,
        issued_at=now - timedelta(days=2),
    )
    db.add(inv_1027)
    db.add(Payment(
        payment_number="PAY-1003",
        order_id=ord_1027.id,
        customer_id=ord_1027.customer_id,
        amount=5000.0,
        payment_method="NEFT",
        reference_note="Advance booking transfer",
        recorded_at=now - timedelta(days=2),
    ))
    db.flush()
    inv_1027.pdf_path = generate_invoice_pdf(inv_1027)

    # ORD-1028: Today's Pending Retail Order (Karthik Rao)
    jeans_32 = variant_lookup["RK-SFJ-IND-32"]
    ord_1028 = Order(
        order_number="ORD-1028",
        customer_id=cust_map["CUST-103"].id,
        order_type="retail",
        status="Pending",
        subtotal=3198.0,
        discount_percent=0.0,
        discount_amount=0.0,
        total_amount=3198.0,
        paid_amount=0.0,
        payment_status="Unpaid",
        payment_due_date=now + timedelta(days=3),
        notes="Demo pending pickup order",
        is_demo=True,
        created_at=now - timedelta(hours=1),
    )
    db.add(ord_1028)
    db.flush()
    db.add(OrderItem(
        order_id=ord_1028.id,
        variant_id=jeans_32.id,
        product_name=jeans_32.product.name,
        size=jeans_32.size,
        color=jeans_32.color,
        sku=jeans_32.sku,
        quantity=2,
        unit_price=1599.0,
        unit_cost=650.0,
        line_total=3198.0,
    ))

    # 9. Demo Quotation (QT-1001 for Deccan Fashion Mart)
    qt_1001 = Quotation(
        quotation_number="QT-1001",
        customer_id=cust_map["CUST-203"].id,
        order_type="wholesale",
        status="Confirmed",
        subtotal=24500.0,
        discount_percent=5.0,
        discount_amount=1225.0,
        total_amount=23275.0,
        has_stock_warning=False,
        valid_until=now + timedelta(days=14),
        notes="Demo wholesale quotation for Kurta & Shirts",
        is_demo=True,
        created_at=now - timedelta(days=1),
    )
    db.add(qt_1001)
    db.flush()
    db.add(QuotationItem(
        quotation_id=qt_1001.id,
        variant_id=kurti_m.id,
        product_name=kurti_m.product.name,
        size=kurti_m.size,
        color=kurti_m.color,
        sku=kurti_m.sku,
        quantity=50,
        available_at_quote=28,
        unit_price=490.0,
        line_total=24500.0,
    ))
    db.flush()
    qt_1001.pdf_path = generate_quotation_pdf(qt_1001)

    # 10. Purchase Orders (PO-1001 pending receipt of 50 cotton shirts, PO-1000 overdue!)
    xl_blue = variant_lookup["RK-MCS-BLU-XL"]
    po_1000 = PurchaseOrder(
        po_number="PO-1000",
        supplier_id=sup_a.id,
        status="Pending",
        total_amount=15300.0,
        expected_delivery_date=now - timedelta(days=5),  # Overdue delivery!
        notes="Demo overdue purchase order for Formal Shirts & Tunics",
        is_demo=True,
        created_at=now - timedelta(days=12),
    )
    db.add(po_1000)
    db.flush()
    db.add(PurchaseOrderItem(
        po_id=po_1000.id,
        variant_id=m_white.id,
        product_name=m_white.product.name,
        size=m_white.size,
        color=m_white.color,
        sku=m_white.sku,
        ordered_qty=30,
        received_qty=0,
        unit_cost=510.0,
        line_total=15300.0,
    ))
    db.flush()
    po_1000.pdf_path = generate_purchase_order_pdf(po_1000)

    po_1001 = PurchaseOrder(
        po_number="PO-1001",
        supplier_id=sup_b.id,
        status="Pending",
        total_amount=14000.0,
        expected_delivery_date=now + timedelta(days=2),
        notes="50 Blue Cotton Casual Shirts ordered from Supplier B at Rs. 280/unit",
        is_demo=True,
        created_at=now - timedelta(days=3),
    )
    db.add(po_1001)
    db.flush()
    db.add(PurchaseOrderItem(
        po_id=po_1001.id,
        variant_id=xl_blue.id,
        product_name=xl_blue.product.name,
        size=xl_blue.size,
        color=xl_blue.color,
        sku=xl_blue.sku,
        ordered_qty=50,
        received_qty=0,
        unit_cost=280.0,
        line_total=14000.0,
    ))
    db.flush()
    po_1001.pdf_path = generate_purchase_order_pdf(po_1001)

    # 11. Demo Return & Exchange Record
    db.add(ReturnRecord(
        return_number="RET-1001",
        order_id=ord_1026.id,
        customer_id=cust_map["CUST-102"].id,
        variant_id=kurti_m.id,
        quantity=1,
        reason="Minor stitching defect near sleeve",
        condition="DAMAGED",
        refund_amount=849.0,
        refund_status="Recorded",
        status="Completed",
        is_demo=True,
        created_at=now - timedelta(days=1),
    ))

    # 12. Scheduled Tasks Registry
    db.add_all([
        ScheduledTask(
            job_name="business_monitoring_scan",
            description="Scans low-stock & out-of-stock variants, pending orders, overdue supplier POs, overdue payments, and 90-day unsold stock.",
            schedule_cron="Every 15 minutes",
            last_status="Ready",
            last_summary="Awaiting initial scan",
            is_enabled=True,
        ),
        ScheduledTask(
            job_name="daily_business_report",
            description="Generates automatic daily sales, revenue, payment, stock, and supplier digest report.",
            schedule_cron="Daily at 20:00",
            last_status="Ready",
            last_summary="Scheduled for 8:00 PM daily",
            is_enabled=True,
        ),
    ])

    # 13. Initial Demo AI Task History Entry
    seed_additional_demo_data(db, settings, now)

    db.add(AITaskHistory(
        task_code="TSK-1000",
        instruction="Initialize RK Fashion World demonstration workspace and verify baseline records",
        category="MONITORING",
        tools_executed_json='["get_business_alerts", "get_sales_summary"]',
        affected_records_json='["25 Demo Products", "7 Demo Orders", "6 Demo Suppliers"]',
        approval_status="NOT_REQUIRED",
        execution_status="Completed",
        result_summary="Loaded demonstration inventory, retail & wholesale customers, supplier catalogs, and active operational alerts.",
        is_automatic=True,
        created_at=now - timedelta(hours=2),
        completed_at=now - timedelta(hours=2),
    ))

    db.commit()
