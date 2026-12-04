"""SQLAlchemy ORM models for RK Fashion World – Autonomous AI Business Agent."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import declared_attr, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class BusinessOwner(Base):
    __tablename__ = "business_owners"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, nullable=False, index=True)
    email = Column(String(160), unique=True, nullable=False, index=True)
    full_name = Column(String(160), nullable=False)
    phone_number = Column(String(40), nullable=True)
    business_name = Column(String(160), nullable=False, default="RK Fashion World")
    owner_code = Column(String(40), unique=True, nullable=True)
    business_id = Column(String(40), unique=True, nullable=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="owner")
    is_email_verified = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class OwnerSession(Base):
    __tablename__ = "owner_sessions"

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("business_owners.id", ondelete="CASCADE"), nullable=False, index=True)
    token_id = Column(String(80), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class OwnerAuthToken(Base):
    __tablename__ = "owner_auth_tokens"

    id = Column(Integer, primary_key=True)
    owner_id = Column(Integer, ForeignKey("business_owners.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    purpose = Column(String(30), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class TenantScoped:
    __tenant_scoped__ = True

    @declared_attr
    def owner_id(cls):
        return Column(Integer, ForeignKey("business_owners.id", ondelete="CASCADE"), nullable=False, index=True)


class BusinessSettings(TenantScoped, Base):
    __tablename__ = "business_settings"

    id = Column(Integer, primary_key=True)
    business_name = Column(String(160), nullable=False, default="RK Fashion World")
    tagline = Column(String(200), nullable=False, default="You Command. AI Executes.")
    logo_url = Column(String(300), nullable=True)
    mode = Column(String(20), nullable=False, default="retail")  # retail | wholesale
    currency = Column(String(10), nullable=False, default="INR")
    default_low_stock_threshold = Column(Integer, nullable=False, default=10)
    default_target_stock = Column(Integer, nullable=False, default=30)
    wholesale_tier1_qty = Column(Integer, nullable=False, default=25)
    wholesale_tier1_discount = Column(Float, nullable=False, default=5.0)
    wholesale_tier2_qty = Column(Integer, nullable=False, default=75)
    wholesale_tier2_discount = Column(Float, nullable=False, default=10.0)
    default_moq = Column(Integer, nullable=False, default=10)
    return_window_days = Column(Integer, nullable=False, default=14)
    exchange_window_days = Column(Integer, nullable=False, default=14)
    unsold_days_threshold = Column(Integer, nullable=False, default=90)
    daily_report_hour = Column(Integer, nullable=False, default=20)
    daily_report_minute = Column(Integer, nullable=False, default=0)
    language = Column(String(20), nullable=False, default="en")  # en | te | tenglish
    theme = Column(String(20), nullable=False, default="light")  # light | dark
    notifications_enabled = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class Category(TenantScoped, Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("owner_id", "name", name="uq_category_owner_name"),
        UniqueConstraint("owner_id", "slug", name="uq_category_owner_slug"),
    )

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    slug = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    products = relationship("Product", back_populates="category")


class Collection(TenantScoped, Base):
    __tablename__ = "collections"
    __table_args__ = (
        UniqueConstraint("owner_id", "name", name="uq_collection_owner_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    season = Column(String(80), nullable=True)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    products = relationship("Product", back_populates="collection")


class Product(TenantScoped, Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku_prefix = Column(String(40), unique=True, nullable=False)
    name = Column(String(180), nullable=False, index=True)
    description = Column(Text, nullable=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    collection_id = Column(Integer, ForeignKey("collections.id"), nullable=True)
    retail_price = Column(Float, nullable=False)
    wholesale_price = Column(Float, nullable=False)
    purchase_cost = Column(Float, nullable=False, default=0.0)
    min_wholesale_qty = Column(Integer, nullable=False, default=10)
    is_active = Column(Boolean, default=True, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    category = relationship("Category", back_populates="products")
    collection = relationship("Collection", back_populates="products")
    images = relationship("ProductImage", back_populates="product", cascade="all, delete-orphan")
    variants = relationship("ProductVariant", back_populates="product", cascade="all, delete-orphan")
    supplier_products = relationship("SupplierProduct", back_populates="product", cascade="all, delete-orphan")


class ProductImage(TenantScoped, Base):
    __tablename__ = "product_images"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    image_url = Column(String(400), nullable=False)
    is_primary = Column(Boolean, default=True, nullable=False)
    uploaded_at = Column(DateTime, default=utcnow, nullable=False)

    product = relationship("Product", back_populates="images")


class ProductVariant(TenantScoped, Base):
    __tablename__ = "product_variants"
    __table_args__ = (
        UniqueConstraint("product_id", "size", "color", name="uq_product_size_color"),
    )

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    sku = Column(String(80), unique=True, nullable=False, index=True)
    size = Column(String(40), nullable=False)
    color = Column(String(60), nullable=False)
    stock_qty = Column(Integer, nullable=False, default=0)
    damaged_qty = Column(Integer, nullable=False, default=0)
    low_stock_threshold = Column(Integer, nullable=False, default=10)
    target_stock_qty = Column(Integer, nullable=False, default=30)
    last_sold_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    product = relationship("Product", back_populates="variants")
    transactions = relationship("InventoryTransaction", back_populates="variant", cascade="all, delete-orphan")


class InventoryTransaction(TenantScoped, Base):
    __tablename__ = "inventory_transactions"

    id = Column(Integer, primary_key=True, index=True)
    variant_id = Column(Integer, ForeignKey("product_variants.id", ondelete="CASCADE"), nullable=False)
    change_qty = Column(Integer, nullable=False)
    previous_qty = Column(Integer, nullable=False)
    new_qty = Column(Integer, nullable=False)
    reason = Column(String(120), nullable=False)
    reference_type = Column(String(60), nullable=True)  # AI_UPDATE | ORDER | PO_RECEIPT | RETURN | EXCHANGE | INITIAL
    reference_id = Column(String(80), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    variant = relationship("ProductVariant", back_populates="transactions")


class Customer(TenantScoped, Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    customer_code = Column(String(40), unique=True, nullable=False)
    name = Column(String(160), nullable=False, index=True)
    phone = Column(String(40), nullable=True)
    email = Column(String(160), nullable=True)
    customer_type = Column(String(20), nullable=False, default="retail")  # retail | wholesale
    business_name = Column(String(180), nullable=True)
    address = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    orders = relationship("Order", back_populates="customer")
    quotations = relationship("Quotation", back_populates="customer")
    payments = relationship("Payment", back_populates="customer")


class Order(TenantScoped, Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(40), unique=True, nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    order_type = Column(String(20), nullable=False, default="retail")  # retail | wholesale
    status = Column(String(30), nullable=False, default="Confirmed")  # Pending | Confirmed | Processing | Ready for Pickup | Completed | Cancelled
    subtotal = Column(Float, nullable=False, default=0.0)
    discount_percent = Column(Float, nullable=False, default=0.0)
    discount_amount = Column(Float, nullable=False, default=0.0)
    total_amount = Column(Float, nullable=False, default=0.0)
    paid_amount = Column(Float, nullable=False, default=0.0)
    payment_status = Column(String(20), nullable=False, default="Unpaid")  # Unpaid | Partial | Paid | Refunded
    payment_due_date = Column(DateTime, nullable=True)
    source_quotation_id = Column(Integer, ForeignKey("quotations.id"), nullable=True)
    notes = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    invoice = relationship("Invoice", back_populates="order", uselist=False)
    payments = relationship("Payment", back_populates="order")


class OrderItem(TenantScoped, Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    variant_id = Column(Integer, ForeignKey("product_variants.id"), nullable=False)
    product_name = Column(String(180), nullable=False)
    size = Column(String(40), nullable=False)
    color = Column(String(60), nullable=False)
    sku = Column(String(80), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    unit_cost = Column(Float, nullable=False, default=0.0)
    line_total = Column(Float, nullable=False)

    order = relationship("Order", back_populates="items")
    variant = relationship("ProductVariant")


class Quotation(TenantScoped, Base):
    __tablename__ = "quotations"

    id = Column(Integer, primary_key=True, index=True)
    quotation_number = Column(String(40), unique=True, nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    order_type = Column(String(20), nullable=False, default="wholesale")
    status = Column(String(30), nullable=False, default="Confirmed")  # Confirmed | Converted | Expired | Cancelled
    subtotal = Column(Float, nullable=False, default=0.0)
    discount_percent = Column(Float, nullable=False, default=0.0)
    discount_amount = Column(Float, nullable=False, default=0.0)
    total_amount = Column(Float, nullable=False, default=0.0)
    has_stock_warning = Column(Boolean, default=False, nullable=False)
    stock_warning_notes = Column(Text, nullable=True)
    pdf_path = Column(String(400), nullable=True)
    valid_until = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    customer = relationship("Customer", back_populates="quotations")
    items = relationship("QuotationItem", back_populates="quotation", cascade="all, delete-orphan")


class QuotationItem(TenantScoped, Base):
    __tablename__ = "quotation_items"

    id = Column(Integer, primary_key=True, index=True)
    quotation_id = Column(Integer, ForeignKey("quotations.id", ondelete="CASCADE"), nullable=False)
    variant_id = Column(Integer, ForeignKey("product_variants.id"), nullable=False)
    product_name = Column(String(180), nullable=False)
    size = Column(String(40), nullable=False)
    color = Column(String(60), nullable=False)
    sku = Column(String(80), nullable=False)
    quantity = Column(Integer, nullable=False)
    available_at_quote = Column(Integer, nullable=False, default=0)
    unit_price = Column(Float, nullable=False)
    line_total = Column(Float, nullable=False)

    quotation = relationship("Quotation", back_populates="items")
    variant = relationship("ProductVariant")


class Invoice(TenantScoped, Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)
    invoice_number = Column(String(40), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), unique=True, nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    total_amount = Column(Float, nullable=False)
    paid_amount = Column(Float, nullable=False, default=0.0)
    balance_due = Column(Float, nullable=False)
    pdf_path = Column(String(400), nullable=True)
    whatsapp_status = Column(
        String(30), nullable=False, default="Not Sent", server_default="Not Sent"
    )
    whatsapp_message_id = Column(String(120), nullable=True)
    whatsapp_sent_to = Column(String(40), nullable=True)
    whatsapp_sent_at = Column(DateTime, nullable=True)
    whatsapp_error = Column(Text, nullable=True)
    issued_at = Column(DateTime, default=utcnow, nullable=False)

    order = relationship("Order", back_populates="invoice")
    customer = relationship("Customer")


class Payment(TenantScoped, Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    payment_number = Column(String(40), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    amount = Column(Float, nullable=False)
    payment_method = Column(String(50), nullable=False, default="Cash / UPI / Bank Transfer")
    reference_note = Column(Text, nullable=True)
    recorded_at = Column(DateTime, default=utcnow, nullable=False)

    order = relationship("Order", back_populates="payments")
    customer = relationship("Customer", back_populates="payments")


class Supplier(TenantScoped, Base):
    __tablename__ = "suppliers"

    id = Column(Integer, primary_key=True, index=True)
    supplier_code = Column(String(40), unique=True, nullable=False)
    name = Column(String(180), nullable=False, index=True)
    contact_person = Column(String(120), nullable=True)
    phone = Column(String(40), nullable=True)
    email = Column(String(160), nullable=True)
    address = Column(Text, nullable=True)
    lead_time_days = Column(Integer, nullable=False, default=5)
    rating = Column(Float, nullable=False, default=4.5)
    notes = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    supplier_products = relationship("SupplierProduct", back_populates="supplier", cascade="all, delete-orphan")
    purchase_orders = relationship("PurchaseOrder", back_populates="supplier")


class SupplierProduct(TenantScoped, Base):
    __tablename__ = "supplier_products"
    __table_args__ = (
        UniqueConstraint("supplier_id", "product_id", name="uq_supplier_product"),
    )

    id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    unit_cost = Column(Float, nullable=False)
    min_order_qty = Column(Integer, nullable=False, default=10)
    lead_time_days = Column(Integer, nullable=False, default=5)

    supplier = relationship("Supplier", back_populates="supplier_products")
    product = relationship("Product", back_populates="supplier_products")


class PurchaseOrder(TenantScoped, Base):
    __tablename__ = "purchase_orders"

    id = Column(Integer, primary_key=True, index=True)
    po_number = Column(String(40), unique=True, nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False)
    status = Column(String(30), nullable=False, default="Pending")  # Pending | Partially Received | Received | Cancelled
    total_amount = Column(Float, nullable=False, default=0.0)
    expected_delivery_date = Column(DateTime, nullable=True)
    pdf_path = Column(String(400), nullable=True)
    notes = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    supplier = relationship("Supplier", back_populates="purchase_orders")
    items = relationship("PurchaseOrderItem", back_populates="purchase_order", cascade="all, delete-orphan")
    receipts = relationship("StockReceipt", back_populates="purchase_order")


class PurchaseOrderItem(TenantScoped, Base):
    __tablename__ = "purchase_order_items"

    id = Column(Integer, primary_key=True, index=True)
    po_id = Column(Integer, ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False)
    variant_id = Column(Integer, ForeignKey("product_variants.id"), nullable=False)
    product_name = Column(String(180), nullable=False)
    size = Column(String(40), nullable=False)
    color = Column(String(60), nullable=False)
    sku = Column(String(80), nullable=False)
    ordered_qty = Column(Integer, nullable=False)
    received_qty = Column(Integer, nullable=False, default=0)
    unit_cost = Column(Float, nullable=False)
    line_total = Column(Float, nullable=False)

    purchase_order = relationship("PurchaseOrder", back_populates="items")
    variant = relationship("ProductVariant")


class StockReceipt(TenantScoped, Base):
    __tablename__ = "stock_receipts"

    id = Column(Integer, primary_key=True, index=True)
    receipt_number = Column(String(40), unique=True, nullable=False)
    po_id = Column(Integer, ForeignKey("purchase_orders.id"), nullable=False)
    notes = Column(Text, nullable=True)
    received_at = Column(DateTime, default=utcnow, nullable=False)

    purchase_order = relationship("PurchaseOrder", back_populates="receipts")
    items = relationship("StockReceiptItem", back_populates="receipt", cascade="all, delete-orphan")


class StockReceiptItem(TenantScoped, Base):
    __tablename__ = "stock_receipt_items"

    id = Column(Integer, primary_key=True, index=True)
    receipt_id = Column(Integer, ForeignKey("stock_receipts.id", ondelete="CASCADE"), nullable=False)
    po_item_id = Column(Integer, ForeignKey("purchase_order_items.id"), nullable=False)
    variant_id = Column(Integer, ForeignKey("product_variants.id"), nullable=False)
    received_qty = Column(Integer, nullable=False)
    condition = Column(String(30), nullable=False, default="Good")

    receipt = relationship("StockReceipt", back_populates="items")


class ReturnRecord(TenantScoped, Base):
    __tablename__ = "returns"

    id = Column(Integer, primary_key=True, index=True)
    return_number = Column(String(40), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    variant_id = Column(Integer, ForeignKey("product_variants.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    reason = Column(Text, nullable=False)
    condition = Column(String(30), nullable=False, default="RESELLABLE")  # RESELLABLE | DAMAGED
    refund_amount = Column(Float, nullable=False, default=0.0)
    refund_status = Column(String(30), nullable=False, default="Pending Refund")
    status = Column(String(30), nullable=False, default="Completed")
    receipt_pdf_path = Column(String(400), nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    order = relationship("Order")
    customer = relationship("Customer")
    variant = relationship("ProductVariant")


class ExchangeRecord(TenantScoped, Base):
    __tablename__ = "exchanges"

    id = Column(Integer, primary_key=True, index=True)
    exchange_number = Column(String(40), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    original_variant_id = Column(Integer, ForeignKey("product_variants.id"), nullable=False)
    replacement_variant_id = Column(Integer, ForeignKey("product_variants.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    reason = Column(Text, nullable=False)
    returned_condition = Column(String(30), nullable=False, default="RESELLABLE")  # RESELLABLE | DAMAGED
    price_difference = Column(Float, nullable=False, default=0.0)
    status = Column(String(30), nullable=False, default="Completed")
    receipt_pdf_path = Column(String(400), nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    order = relationship("Order")
    customer = relationship("Customer")
    original_variant = relationship("ProductVariant", foreign_keys=[original_variant_id])
    replacement_variant = relationship("ProductVariant", foreign_keys=[replacement_variant_id])


class Notification(TenantScoped, Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    alert_key = Column(String(160), unique=True, nullable=False, index=True)
    category = Column(String(50), nullable=False)  # INVENTORY | ORDER | SUPPLIER | PAYMENT | UNSOLD | REPORT
    severity = Column(String(20), nullable=False, default="warning")  # info | warning | critical
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    suggested_action_label = Column(String(100), nullable=True)
    suggested_action_prompt = Column(Text, nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    is_resolved = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class AIConversation(TenantScoped, Base):
    __tablename__ = "ai_conversations"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False, default="Command Session")
    mode = Column(String(20), nullable=False, default="retail")
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    messages = relationship("AIMessage", back_populates="conversation", cascade="all, delete-orphan")


class AIMessage(TenantScoped, Base):
    __tablename__ = "ai_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    attachments_json = Column(Text, nullable=True)
    tool_calls_json = Column(Text, nullable=True)
    execution_stages_json = Column(Text, nullable=True)
    structured_cards_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    conversation = relationship("AIConversation", back_populates="messages")


class PendingAction(TenantScoped, Base):
    __tablename__ = "pending_actions"

    id = Column(Integer, primary_key=True, index=True)
    action_token = Column(String(80), unique=True, nullable=False, index=True)
    conversation_id = Column(Integer, ForeignKey("ai_conversations.id"), nullable=True)
    action_type = Column(String(80), nullable=False)
    category = Column(String(50), nullable=False)
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=False)
    payload_json = Column(Text, nullable=False)
    preview_json = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, default="AWAITING_APPROVAL")  # AWAITING_APPROVAL | EXECUTING | COMPLETED | CANCELLED | FAILED
    error_message = Column(Text, nullable=True)
    result_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    resolved_at = Column(DateTime, nullable=True)


class AITaskHistory(TenantScoped, Base):
    __tablename__ = "ai_task_history"

    id = Column(Integer, primary_key=True, index=True)
    task_code = Column(String(40), unique=True, nullable=False, index=True)
    conversation_id = Column(Integer, ForeignKey("ai_conversations.id"), nullable=True)
    pending_action_id = Column(Integer, ForeignKey("pending_actions.id"), nullable=True)
    instruction = Column(Text, nullable=False)
    category = Column(String(50), nullable=False)  # INVENTORY | PRODUCT | ORDER | BILLING | SUPPLIER | RETURN | REPORT | SETTINGS | MONITORING
    tools_executed_json = Column(Text, nullable=True)
    affected_records_json = Column(Text, nullable=True)
    before_state_json = Column(Text, nullable=True)
    after_state_json = Column(Text, nullable=True)
    approval_status = Column(String(30), nullable=False, default="NOT_REQUIRED")  # NOT_REQUIRED | AWAITING_APPROVAL | APPROVED | CANCELLED
    execution_status = Column(String(30), nullable=False, default="Processing")  # Processing | Awaiting Information | Awaiting Approval | Completed | Failed
    result_summary = Column(Text, nullable=True)
    is_automatic = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)


class ScheduledTask(TenantScoped, Base):
    __tablename__ = "scheduled_tasks"

    id = Column(Integer, primary_key=True, index=True)
    job_name = Column(String(100), unique=True, nullable=False)
    description = Column(Text, nullable=False)
    schedule_cron = Column(String(100), nullable=False)
    last_run_at = Column(DateTime, nullable=True)
    next_run_at = Column(DateTime, nullable=True)
    last_status = Column(String(30), nullable=False, default="Idle")
    last_summary = Column(Text, nullable=True)
    is_enabled = Column(Boolean, default=True, nullable=False)


class BusinessReport(TenantScoped, Base):
    __tablename__ = "business_reports"

    id = Column(Integer, primary_key=True, index=True)
    report_number = Column(String(40), unique=True, nullable=False, index=True)
    report_type = Column(String(30), nullable=False, default="DAILY")  # DAILY | WEEKLY | MONTHLY | UNSOLD
    title = Column(String(200), nullable=False)
    summary_json = Column(Text, nullable=False)
    pdf_path = Column(String(400), nullable=True)
    csv_path = Column(String(400), nullable=True)
    generated_by = Column(String(40), nullable=False, default="OWNER_COMMAND")  # OWNER_COMMAND | AUTOMATIC
    created_at = Column(DateTime, default=utcnow, nullable=False)
