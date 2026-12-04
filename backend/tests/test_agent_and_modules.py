"""Comprehensive automated tests covering Functional Tests 1-15."""

import importlib
import json
import logging
import os
from pathlib import Path
import smtplib
from types import SimpleNamespace
import sys
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import URL, make_url
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import database as database_module
from app.agent.action_executor import confirm_pending_action
from app.agent.orchestrator import run_agent_turn
from app.agent.tools import execute_tool
from app.config import PROJECT_ROOT, Settings
from app.database import (
    Base,
    SessionLocal,
    backfill_legacy_tenant_data,
    ensure_invoice_whatsapp_columns,
    ensure_owner_identity_columns,
    ensure_owner_scoped_catalog_uniques,
    ensure_tenant_columns,
    tenant_scope,
)
from app.demo_samples import DEMO_IMAGE_FILES
from app.main import app
main_module = importlib.import_module("app.main")
from app.models import (
    AIConversation,
    BusinessOwner,
    Category,
    Customer,
    ExchangeRecord,
    InventoryTransaction,
    Invoice,
    Order,
    Payment,
    Product,
    ProductImage,
    ProductVariant,
    PurchaseOrder,
    Quotation,
    ReturnRecord,
    Supplier,
    SupplierProduct,
)
from app.seed import DEMO_PRODUCTS, seed_database
from app.services.monitoring_service import generate_business_report, run_business_monitoring_scan
from app.services.product_service import execute_create_product
from app.services.supplier_return_service import check_return_eligibility, compare_suppliers


def test_relative_sqlite_database_url_is_anchored_to_repository_root():
    original_cwd = Path.cwd()
    try:
        os.chdir(BACKEND_DIR)
        configured_url = Settings(database_url="sqlite:///./rk_fashion.db").database_url
    finally:
        os.chdir(original_cwd)

    assert Path(make_url(configured_url).database) == PROJECT_ROOT / "rk_fashion.db"


def test_sqlite_records_survive_a_fresh_engine(tmp_path):
    database_url = URL.create("sqlite", database=str(tmp_path / "restart-check.db"))
    first_engine = create_engine(database_url, future=True)
    Base.metadata.create_all(first_engine)
    first_sessions = sessionmaker(bind=first_engine, future=True)
    db = first_sessions()
    try:
        owner = BusinessOwner(
            username="restart-check-owner",
            email="restart-check@example.invalid",
            full_name="Restart Check",
            password_hash="test-hash",
        )
        db.add(owner)
        db.flush()
        owner_id = owner.id
        with tenant_scope(owner_id):
            db.add(Category(name="Restart Check", slug="restart-check"))
            db.commit()
    finally:
        db.close()
        first_engine.dispose()

    second_engine = create_engine(database_url, future=True)
    second_sessions = sessionmaker(bind=second_engine, future=True)
    db = second_sessions()
    try:
        with tenant_scope(owner_id):
            category = db.query(Category).filter(Category.slug == "restart-check").one()
            assert category.owner_id == owner_id
    finally:
        db.close()
        second_engine.dispose()


def test_legacy_invoice_schema_gets_whatsapp_columns_idempotently():
    migration_engine = create_engine("sqlite:///:memory:", future=True)
    try:
        with migration_engine.begin() as connection:
            connection.execute(text("""
                CREATE TABLE invoices (
                    id INTEGER PRIMARY KEY,
                    invoice_number VARCHAR(40) NOT NULL,
                    order_id INTEGER NOT NULL,
                    customer_id INTEGER NOT NULL,
                    total_amount FLOAT NOT NULL,
                    paid_amount FLOAT NOT NULL,
                    balance_due FLOAT NOT NULL,
                    pdf_path VARCHAR(400),
                    issued_at DATETIME NOT NULL
                )
            """))

        ensure_invoice_whatsapp_columns(migration_engine)
        ensure_invoice_whatsapp_columns(migration_engine)

        columns = {column["name"] for column in inspect(migration_engine).get_columns("invoices")}
        assert {
            "whatsapp_status",
            "whatsapp_message_id",
            "whatsapp_sent_to",
            "whatsapp_sent_at",
            "whatsapp_error",
        } <= columns
        with migration_engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO invoices (
                    invoice_number, order_id, customer_id, total_amount,
                    paid_amount, balance_due, issued_at
                ) VALUES ('INV-LEGACY-TEST', 1, 1, 10, 0, 10, CURRENT_TIMESTAMP)
            """))
            assert connection.execute(text(
                "SELECT whatsapp_status FROM invoices WHERE invoice_number = 'INV-LEGACY-TEST'"
            )).scalar_one() == "Not Sent"
    finally:
        migration_engine.dispose()


def test_legacy_schema_tenant_upgrade_preserves_owner_and_scopes_catalog_uniques():
    migration_engine = create_engine("sqlite:///:memory:", future=True)
    try:
        with migration_engine.begin() as connection:
            connection.execute(text("""
                CREATE TABLE business_owners (
                    id INTEGER PRIMARY KEY,
                    username VARCHAR(80) NOT NULL,
                    email VARCHAR(160) NOT NULL,
                    full_name VARCHAR(160) NOT NULL,
                    password_hash VARCHAR(255) NOT NULL,
                    role VARCHAR(32) NOT NULL,
                    created_at DATETIME NOT NULL
                )
            """))
            connection.execute(text("""
                INSERT INTO business_owners
                    (id, username, email, full_name, password_hash, role, created_at)
                VALUES (1, 'legacy', 'legacy@example.com', 'Legacy Owner', 'hash', 'owner', CURRENT_TIMESTAMP)
            """))
            connection.execute(text("""
                CREATE TABLE categories (
                    id INTEGER PRIMARY KEY,
                    name VARCHAR(100) NOT NULL UNIQUE,
                    slug VARCHAR(100) NOT NULL UNIQUE,
                    description TEXT,
                    created_at DATETIME NOT NULL
                )
            """))
            connection.execute(text("""
                INSERT INTO categories (id, name, slug, created_at)
                VALUES (1, 'Clothing', 'clothing', CURRENT_TIMESTAMP)
            """))
            connection.execute(text("""
                CREATE TABLE collections (
                    id INTEGER PRIMARY KEY,
                    name VARCHAR(120) NOT NULL UNIQUE,
                    season VARCHAR(80),
                    description TEXT,
                    is_active BOOLEAN NOT NULL,
                    created_at DATETIME NOT NULL
                )
            """))
            connection.execute(text("""
                INSERT INTO collections (id, name, is_active, created_at)
                VALUES (1, 'Seasonal', 1, CURRENT_TIMESTAMP)
            """))

        ensure_owner_identity_columns(migration_engine)
        ensure_tenant_columns(migration_engine)
        backfill_legacy_tenant_data(migration_engine)
        ensure_owner_scoped_catalog_uniques(migration_engine)

        with migration_engine.connect() as connection:
            owner = connection.execute(text(
                "SELECT owner_code, business_id FROM business_owners WHERE id = 1"
            )).one()
            assert owner[0] == "OWN-00000001"
            assert owner[1] == "BIZ-00000001"
            assert connection.execute(text(
                "SELECT owner_id FROM categories WHERE id = 1"
            )).scalar_one() == 1
            assert connection.execute(text(
                "SELECT owner_id FROM collections WHERE id = 1"
            )).scalar_one() == 1
            connection.execute(text(
                "INSERT INTO categories (id, owner_id, name, slug, created_at) "
                "VALUES (2, 2, 'Clothing', 'clothing', CURRENT_TIMESTAMP)"
            ))
    finally:
        migration_engine.dispose()


@pytest.fixture(scope="module", autouse=True)
def isolated_test_database(tmp_path_factory):
    original_engine = database_module.engine
    original_main_engine = main_module.engine
    original_bind = SessionLocal.kw["bind"]
    test_db_path = tmp_path_factory.mktemp("rk-fashion-test-db") / "test.db"
    test_engine = create_engine(
        URL.create("sqlite", database=str(test_db_path)),
        connect_args={"check_same_thread": False},
        future=True,
    )
    event.listen(test_engine, "connect", database_module._set_sqlite_pragma)
    SessionLocal.configure(bind=test_engine)
    database_module.engine = test_engine
    main_module.engine = test_engine
    Base.metadata.create_all(bind=test_engine)
    try:
        yield
    finally:
        SessionLocal.configure(bind=original_bind)
        database_module.engine = original_engine
        main_module.engine = original_main_engine
        test_engine.dispose()


@pytest.fixture(scope="module")
def client(isolated_test_database):
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()

    with TestClient(app) as tc:
        yield tc


@pytest.fixture(scope="module")
def owner_headers(client):
    resp = client.post(
        "/api/auth/login",
        json={"identifier": "owner@rkfashionworld.com", "password": "RKFashion@2026"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_demo_seed_is_idempotent_and_relationally_consistent(client):
    db = SessionLocal()
    try:
        models = [
            (Product, Product.is_demo == True),
            (Customer, Customer.is_demo == True),
            (Supplier, Supplier.is_demo == True),
            (Order, Order.is_demo == True),
            (Quotation, Quotation.is_demo == True),
            (PurchaseOrder, PurchaseOrder.is_demo == True),
            (ReturnRecord, ReturnRecord.is_demo == True),
            (ExchangeRecord, ExchangeRecord.is_demo == True),
        ]
        before = {
            model.__name__: db.query(model).filter(condition).count()
            for model, condition in models
        }
        before_related = {
            "variants": db.query(ProductVariant).join(Product).filter(Product.is_demo == True).count(),
            "supplier_products": db.query(SupplierProduct).join(Supplier).filter(Supplier.is_demo == True).count(),
            "invoices": db.query(Invoice).join(Order).filter(Order.is_demo == True).count(),
            "payments": db.query(Payment).join(Order).filter(Order.is_demo == True).count(),
            "inventory_transactions": db.query(InventoryTransaction).join(ProductVariant).join(Product).filter(Product.is_demo == True).count(),
        }

        seed_database(db)

        after = {
            model.__name__: db.query(model).filter(condition).count()
            for model, condition in models
        }
        assert after == before
        after_related = {
            "variants": db.query(ProductVariant).join(Product).filter(Product.is_demo == True).count(),
            "supplier_products": db.query(SupplierProduct).join(Supplier).filter(Supplier.is_demo == True).count(),
            "invoices": db.query(Invoice).join(Order).filter(Order.is_demo == True).count(),
            "payments": db.query(Payment).join(Order).filter(Order.is_demo == True).count(),
            "inventory_transactions": db.query(InventoryTransaction).join(ProductVariant).join(Product).filter(Product.is_demo == True).count(),
        }
        assert after_related == before_related
        assert db.connection().exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
        assert db.query(ProductVariant).filter(ProductVariant.sku == "RK-MCS-BLU-M").first().stock_qty == 18
        assert db.query(ProductVariant).filter(ProductVariant.sku == "RK-MCS-BLU-XL").first().stock_qty == 4
        assert db.query(ProductVariant).filter(ProductVariant.sku == "RK-FMS-WHI-M").first().stock_qty == 8
        assert db.query(ProductVariant).filter(ProductVariant.sku == "RK-CSK-BLA-FREESIZE").first().stock_qty == 63
        assert db.query(ProductVariant).filter(ProductVariant.sku == "RK-LBT-CHE-34").first().stock_qty == 20

        for invoice in db.query(Invoice).join(Order).filter(Order.is_demo == True).all():
            assert invoice.total_amount == invoice.order.total_amount
            assert invoice.paid_amount == invoice.order.paid_amount
            assert invoice.balance_due == round(invoice.total_amount - invoice.paid_amount, 2)
            assert round(sum(payment.amount for payment in invoice.order.payments), 2) == invoice.paid_amount

        for product in db.query(Product).filter(Product.is_demo == True).all():
            expected_url = f"/uploads/products/{DEMO_IMAGE_FILES[product.sku_prefix]}"
            assert any(image.image_url == expected_url and image.is_primary for image in product.images)

        comparison = compare_suppliers(db, "Blue Cotton Casual Shirt", 50)
        assert len(comparison["offers"]) >= 4
        assert comparison["recommended_supplier"]["unit_cost"] == 280.0
        assert all("payment_terms" in offer for offer in comparison["offers"])

        blue_l = db.query(ProductVariant).filter(ProductVariant.sku == "RK-MCS-BLU-L").first()
        eligibility = check_return_eligibility(db, "ORD-1025", blue_l.id, 1)
        assert eligibility["eligible"] is True
    finally:
        db.close()


def test_15_owner_only_and_auth_protection(client):
    # Unauthenticated access to business endpoints must fail
    assert client.get("/api/inventory").status_code == 401
    assert client.get("/api/orders").status_code == 401
    # No customer registration, shopping cart, or checkout routes exist
    assert client.post("/api/auth/register", json={}).status_code == 422
    assert client.get("/api/cart").status_code == 404


def test_product_creation_without_photo_does_not_create_placeholder_image(client):
    db = SessionLocal()
    try:
        result = execute_create_product(db, {
            "name": "No Image Regression Test",
            "retail_price": 499,
            "wholesale_price": 350,
            "category": "Men's Clothing",
            "variants": [{"size": "M", "color": "Blue", "stock_qty": 0}],
        })
        product = db.query(Product).filter_by(sku_prefix=result["product"]["sku_prefix"]).one()
        assert result["product"]["image_url"] is None
        assert db.query(ProductImage).filter_by(product_id=product.id).count() == 0
    finally:
        db.rollback()
        db.close()


def test_01_ai_product_creation_with_image_and_variants(client, owner_headers):
    # Upload a sample image
    upload = client.post(
        "/api/agent/upload",
        headers=owner_headers,
        files={"file": ("test_shirt.png", b"\x89PNG\r\n\x1a\nfakeimagedata", "image/png")},
    )
    assert upload.status_code == 200
    img_url = upload.json()["url"]

    db = SessionLocal()
    try:
        conv = AIConversation(title="Test 1")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        pa = execute_tool(
            db,
            "prepare_product_creation",
            {
                "name": "Test Royal Linen Shirt",
                "category": "Men's Clothing",
                "collection": "Summer Collection",
                "retail_price": 799,
                "wholesale_price": 450,
                "purchase_cost": 300,
                "image_url": img_url,
                "variants": [
                    {"size": "M", "color": "Blue", "stock_qty": 20},
                    {"size": "L", "color": "Blue", "stock_qty": 20},
                    {"size": "XL", "color": "Blue", "stock_qty": 20},
                ],
            },
            conv.id,
            "Add this blue linen shirt in M, L and XL sizes with 20 pieces each.",
        )
        assert pa["status"] == "AWAITING_APPROVAL"

        res = confirm_pending_action(db, pa["action_token"])
        assert res["status"] == "COMPLETED"
        prod = res["result"]["product"]
        assert prod["total_stock"] == 60
        assert len(prod["variants"]) == 3
        assert prod["image_url"] == img_url
    finally:
        db.close()


def test_02_ai_inventory_update_and_persistence(client, owner_headers):
    db = SessionLocal()
    try:
        variant = db.query(ProductVariant).filter(ProductVariant.sku == "RK-MCS-BLU-XL").first()
        prev = variant.stock_qty
        conv = AIConversation(title="Test 2")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        pa = execute_tool(
            db,
            "prepare_stock_update",
            {
                "updates": [{"variant_id": variant.id, "mode": "add", "quantity": 20, "reason": "Restocked XL shirts"}],
                "summary": "Add 20 XL Blue Cotton Shirts",
            },
            conv.id,
            "Add 20 XL blue cotton shirts to inventory.",
        )
        res = confirm_pending_action(db, pa["action_token"])
        assert res["status"] == "COMPLETED"
        db.refresh(variant)
        assert variant.stock_qty == prev + 20

        # Test 12: Confirming the same action twice must NOT execute again
        dup = confirm_pending_action(db, pa["action_token"])
        assert dup["already_executed"] is True
        db.refresh(variant)
        assert variant.stock_qty == prev + 20
    finally:
        db.close()


def test_03_insufficient_stock_prevention():
    db = SessionLocal()
    try:
        # Embroidered Anarkali Set L has 26 units
        variant = db.query(ProductVariant).filter(ProductVariant.sku == "RK-EAS-MAR-L").first()
        assert variant.stock_qty == 26
        conv = AIConversation(title="Test 3")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        res = execute_tool(
            db,
            "prepare_order",
            {
                "customer_id": 1,
                "order_type": "retail",
                "items": [{"variant_id": variant.id, "quantity": 50}],
            },
            conv.id,
            "Create order for 50 units",
        )
        assert res["status"] == "INSUFFICIENT_STOCK"
        assert res["pricing"]["items"][0]["shortage"] == 24
    finally:
        db.close()


def test_04_complete_order_automation_and_invoice():
    db = SessionLocal()
    try:
        variant = db.query(ProductVariant).filter(ProductVariant.sku == "RK-MCS-BLU-XL").first()
        before_stock = variant.stock_qty
        conv = AIConversation(title="Test 4")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        pa = execute_tool(
            db,
            "prepare_order",
            {
                "customer_id": 1,
                "order_type": "retail",
                "items": [{"variant_id": variant.id, "quantity": 10}],
            },
            conv.id,
            "Create an order for Ramesh for 10 XL blue cotton shirts and generate the invoice.",
        )
        res = confirm_pending_action(db, pa["action_token"])
        assert res["status"] == "COMPLETED"
        assert res["result"]["invoice"]["pdf_url"].endswith(".pdf")
        db.refresh(variant)
        assert variant.stock_qty == before_stock - 10
    finally:
        db.close()


def test_05_wholesale_quotation_discount_warning_and_no_stock_change():
    db = SessionLocal()
    try:
        variant = db.query(ProductVariant).filter(ProductVariant.sku == "RK-EAS-MAR-L").first()
        stock_before = variant.stock_qty
        cust = execute_tool(db, "find_customer", {"query": "Sri Garments"}, None, "")["customers"][0]
        conv = AIConversation(title="Test 5")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        pa = execute_tool(
            db,
            "prepare_quotation",
            {
                "customer_id": cust["id"],
                "order_type": "wholesale",
                "items": [{"variant_id": variant.id, "quantity": 50}],
            },
            conv.id,
            "Generate a wholesale quotation for Sri Garments for 50 Embroidered Anarkali Sets.",
        )
        res = confirm_pending_action(db, pa["action_token"])
        q = res["result"]["quotation"]
        assert q["subtotal"] == 72500.0
        assert q["discount_percent"] == 5.0
        assert q["discount_amount"] == 3625.0
        assert q["total_amount"] == 68875.0
        assert q["has_stock_warning"] is True
        assert q["pdf_url"].endswith(".pdf")

        db.refresh(variant)
        assert variant.stock_qty == stock_before  # Quotation must NOT change stock
    finally:
        db.close()


def test_06_and_07_supplier_comparison_po_and_received_stock():
    db = SessionLocal()
    try:
        comp = execute_tool(db, "compare_suppliers", {"product_query": "Blue Cotton Casual Shirt", "quantity": 50}, None, "")
        assert comp["recommended_supplier"]["unit_cost"] == 280.0
        sup_b_id = comp["recommended_supplier"]["supplier_id"]

        variant = db.query(ProductVariant).filter(ProductVariant.sku == "RK-MCS-BLU-XL").first()
        stock_before = variant.stock_qty

        conv = AIConversation(title="Test 6-7")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        pa_po = execute_tool(
            db,
            "prepare_purchase_order",
            {
                "supplier_id": sup_b_id,
                "items": [{"variant_id": variant.id, "quantity": 50}],
            },
            conv.id,
            "Create a purchase order for 50 cotton shirts from Supplier B.",
        )
        res_po = confirm_pending_action(db, pa_po["action_token"])
        po_num = res_po["result"]["purchase_order"]["po_number"]
        assert res_po["result"]["purchase_order"]["pdf_url"].endswith(".pdf")

        # Stock must NOT increase on PO creation
        db.refresh(variant)
        assert variant.stock_qty == stock_before

        # Test 7: Receive stock for PO
        pa_rec = execute_tool(db, "prepare_stock_receipt", {"po_number": po_num}, conv.id, f"Received all 50 shirts from {po_num}")
        res_rec = confirm_pending_action(db, pa_rec["action_token"])
        assert res_rec["result"]["po_status"] == "Received"
        db.refresh(variant)
        assert variant.stock_qty == stock_before + 50

        # Duplicate receipt prevented
        dup_rec = execute_tool(db, "prepare_stock_receipt", {"po_number": po_num}, conv.id, "Receive again")
        assert "error" in dup_rec
    finally:
        db.close()


def test_08_product_exchange():
    db = SessionLocal()
    try:
        l_var = db.query(ProductVariant).filter(ProductVariant.sku == "RK-MCS-BLU-L").first()
        xl_var = db.query(ProductVariant).filter(ProductVariant.sku == "RK-MCS-BLU-XL").first()
        l_before = l_var.stock_qty
        xl_before = xl_var.stock_qty

        conv = AIConversation(title="Test 8")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        pa = execute_tool(
            db,
            "prepare_exchange",
            {
                "order_number": "ORD-1025",
                "original_variant_id": l_var.id,
                "replacement_variant_id": xl_var.id,
                "quantity": 1,
                "returned_condition": "RESELLABLE",
                "reason": "Size upgrade from L to XL",
            },
            conv.id,
            "Ramesh purchased an L-size blue cotton shirt. Exchange it with XL size.",
        )
        res = confirm_pending_action(db, pa["action_token"])
        assert res["status"] == "COMPLETED"
        db.refresh(l_var)
        db.refresh(xl_var)
        assert l_var.stock_qty == l_before + 1
        assert xl_var.stock_qty == xl_before - 1
    finally:
        db.close()


def test_09_and_10_automatic_monitoring_and_daily_report(client, owner_headers):
    db = SessionLocal()
    try:
        owner_id = db.query(BusinessOwner.id).order_by(BusinessOwner.id).first()[0]
        with tenant_scope(owner_id):
            scan = run_business_monitoring_scan(db, record_history=True)
            assert scan["overdue_po_count"] >= 1
            assert scan["pending_payments_count"] >= 1
            assert scan["unsold_count"] >= 1

            rep = generate_business_report(db, report_type="DAILY", generated_by="AUTOMATIC")
            db.commit()
        assert rep["pdf_url"].endswith(".pdf")
        assert rep["csv_url"].endswith(".csv")
    finally:
        db.close()

    resp = client.get("/api/reports", headers=owner_headers)
    assert resp.status_code == 200
    assert len(resp.json()["reports"]) >= 1


def test_11_multi_step_context_awareness_with_mock_groq():
    """Verify multi-step tool loop + context follow-up ('Change quantity to 40' -> 'Confirm it' -> 'Convert to order')."""
    db = SessionLocal()
    try:
        conv = AIConversation(title="Context Test")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        variant = db.query(ProductVariant).filter(ProductVariant.sku == "RK-MCS-BLU-L").first()
        cust = execute_tool(db, "find_customer", {"query": "Sri Garments"}, None, "")["customers"][0]

        class FakeGroq:
            def __init__(self, script):
                self.script = script
                self.idx = 0
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

            def create(self, **kwargs):
                turn = self.script[self.idx]
                self.idx += 1
                return turn

        def tc(id_, name, args):
            return SimpleNamespace(id=id_, function=SimpleNamespace(name=name, arguments=json.dumps(args)))

        def msg(content="", tool_calls=None):
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=tool_calls or []))])

        # Turn 1: prepare quotation for 50
        fake1 = FakeGroq([
            msg(tool_calls=[tc("c1", "prepare_quotation", {"customer_id": cust["id"], "order_type": "wholesale", "items": [{"variant_id": variant.id, "quantity": 50}]})]),
            msg(content="Prepared wholesale quotation for 50 units. Shall I proceed?"),
        ])
        r1 = run_agent_turn(db, conv, "Generate a quotation for 50 cotton shirts for Sri Garments.", groq_client_override=fake1)
        assert r1["ok"] is True
        tok1 = r1["cards"]["pending_actions"][0]["action_token"]

        # Turn 2: Change quantity to 40 -> supersedes previous pending action
        fake2 = FakeGroq([
            msg(tool_calls=[tc("c2", "prepare_quotation", {"customer_id": cust["id"], "order_type": "wholesale", "items": [{"variant_id": variant.id, "quantity": 40}]})]),
            msg(content="Updated quotation to 40 units. Ready to confirm."),
        ])
        r2 = run_agent_turn(db, conv, "Change the quantity to 40.", groq_client_override=fake2)
        tok2 = r2["cards"]["pending_actions"][0]["action_token"]
        assert tok2 != tok1

        # Turn 3: Confirm it in natural language
        fake3 = FakeGroq([
            msg(tool_calls=[tc("c3", "confirm_pending_action", {"action_token": tok2})]),
            msg(content="Quotation confirmed and saved!"),
        ])
        r3 = run_agent_turn(db, conv, "Confirm it.", groq_client_override=fake3)
        assert r3["cards"]["verifications"][0]["status"] == "COMPLETED"
    finally:
        db.close()


def test_13_failure_handling_when_groq_unavailable(monkeypatch):
    from app import config

    monkeypatch.setattr(config.get_settings(), "groq_api_key", "")
    db = SessionLocal()
    try:
        conv = AIConversation(title="Failure Test")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        orders_before = db.query(Order).count()
        res = run_agent_turn(db, conv, "Create order for 5 shirts")
        assert res["ok"] is False
        assert "GROQ_API_KEY" in res["error"]
        assert db.query(Order).count() == orders_before
    finally:
        db.close()


def test_14_no_manual_business_forms_and_all_modules_work(client, owner_headers):
    # Verify all 7 business module endpoints + activity + settings respond cleanly
    for path in [
        "/api/dashboard/overview",
        "/api/inventory",
        "/api/products",
        "/api/orders",
        "/api/billing",
        "/api/suppliers",
        "/api/returns",
        "/api/reports",
        "/api/activity",
        "/api/settings",
    ]:
        r = client.get(path, headers=owner_headers)
        assert r.status_code == 200, f"Failed on {path}"

    # Verify zero manual CRUD forms exist across the 7 module pages in React source
    pages_dir = BACKEND_DIR.parent / "frontend" / "src" / "pages"
    for page_name in [
        "InventoryPage.jsx",
        "ProductsPage.jsx",
        "OrdersPage.jsx",
        "BillingPage.jsx",
        "SuppliersPage.jsx",
        "ReturnsPage.jsx",
        "ReportsPage.jsx",
    ]:
        content = (pages_dir / page_name).read_text(encoding="utf-8")
        assert "<form" not in content.lower(), f"Manual <form> found in {page_name}"
        assert "openAgentWithPrompt" in content, f"Missing AI trigger in {page_name}"


def test_16_nullable_optional_tool_params_and_retry_recovery():
    """Verify null optional parameters across tools, plural search, and tool_use_failed retry recovery."""
    db = SessionLocal()
    try:
        # 1. check_stock with explicit None for size, color, required_qty
        res_all = execute_tool(
            db,
            "check_stock",
            {"product_query": "Oversized Charcoal T-Shirt", "size": None, "color": None, "required_qty": None},
            None,
            "",
        )
        assert res_all["count"] == 3

        # 2. Plural search + required_qty across multiple matching variants
        res_xl = execute_tool(
            db,
            "check_stock",
            {"product_query": "shirts", "size": "XL", "color": None, "required_qty": 10},
            None,
            "",
        )
        assert res_xl["count"] >= 2
        assert "requested_qty" in res_xl

        # 3. Null optionals across reporting, supplier, customer, return tools
        assert execute_tool(db, "get_low_stock", {"category_filter": None}, None, "")["count"] >= 1
        assert execute_tool(db, "get_sales_summary", {"period": None}, None, "")["period"] == "today"
        assert execute_tool(db, "find_customer", {"query": None, "customer_type": None}, None, "")["count"] >= 1
        assert execute_tool(db, "find_supplier", {"query": None}, None, "")["count"] >= 3
        elig_all = execute_tool(db, "check_return_eligibility", {"order_number": "ORD-1025", "variant_id": None, "quantity": None}, None, "")
        assert "items" in elig_all and len(elig_all["items"]) >= 1

        # 4. Controlled retry recovery on Groq tool_use_failed
        conv = AIConversation(title="Retry Test")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        class RetryGroq:
            def __init__(self):
                self.calls = 0
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

            def create(self, **kwargs):
                self.calls += 1
                if self.calls == 1:
                    raise RuntimeError("Error code: 400 - {'error': {'code': 'tool_use_failed', 'message': 'did not match schema'}}")
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content="Recovered cleanly and checked stock.", tool_calls=[]))]
                )

        retry_res = run_agent_turn(db, conv, "Check stock availability for Oversized Charcoal T-Shirt.", groq_client_override=RetryGroq())
        assert retry_res["ok"] is True
        assert "Recovered cleanly" in retry_res["reply"]
    finally:
        db.close()


def test_17_rate_limit_rpm_tpm_retry_and_token_optimization():
    """Verify RPM/TPM detection, Retry-After compliance, retry exhaustion, no duplicate writes, and tool pruning."""
    from app.agent.rate_limiter import (
        GroqRateLimitExceeded,
        call_groq_with_rate_limit_handling,
        compact_tool_result,
        detect_rate_limit_type,
        parse_duration_seconds,
        select_relevant_tools,
    )
    from app.agent.tools import AGENT_TOOLS

    assert parse_duration_seconds("2.5") == 2.5
    assert parse_duration_seconds("1m30s") == 90.0
    assert parse_duration_seconds("500ms") == 0.5

    # Token optimization: restock command should only load relevant supplier/inventory tools, not all 42
    selected, groups = select_relevant_tools(AGENT_TOOLS, "Prepare a restock plan for all low-stock clothing products.")
    assert len(selected) < len(AGENT_TOOLS) // 2
    assert "prepare_restock_plan" in [t["function"]["name"] for t in selected]
    assert "supplier" in groups

    # Result compaction removes bulky metadata fields
    compacted = compact_tool_result("search_inventory", {
        "count": 2,
        "items": [{"variant_id": 1, "product_name": "Shirt", "image_url": "/uploads/x.svg", "created_at": "2026-01-01", "stock_qty": 5}],
    })
    assert "image_url" not in compacted["items"][0]
    assert "created_at" not in compacted["items"][0]

    class Fake429Error(Exception):
        def __init__(self, msg, headers):
            super().__init__(msg)
            self.status_code = 429
            self.response = SimpleNamespace(status_code=429, headers=headers)

    # 1. RPM detection + successful retry after wait
    rpm_err = Fake429Error(
        "Rate limit reached for requests per minute (RPM)",
        {"retry-after": "1", "x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "1s"},
    )
    assert detect_rate_limit_type(rpm_err, {"x-ratelimit-remaining-requests": "0"}) == "RPM"

    slept = []

    class RpmRecoverClient:
        def __init__(self):
            self.calls = 0
            self.models_seen = []
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            self.calls += 1
            self.models_seen.append(kwargs["model"])
            if self.calls == 1:
                raise rpm_err
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Your request was successfully processed.", tool_calls=[]))])

    client_rpm = RpmRecoverClient()
    resp, model_used = call_groq_with_rate_limit_handling(
        client_rpm,
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": "hi"}],
        tools=[],
        max_retries=3,
        sleep_fn=lambda s: slept.append(s),
    )
    assert client_rpm.calls == 2
    assert model_used == "openai/gpt-oss-120b"
    assert client_rpm.models_seen == ["openai/gpt-oss-120b", "openai/gpt-oss-120b"]
    assert len(slept) == 1 and slept[0] >= 1.0

    # 2. TPM detection + max retry exhaustion -> friendly error & zero duplicate DB writes
    tpm_err = Fake429Error(
        "Rate limit reached on tokens per minute (TPM)",
        {"x-ratelimit-remaining-tokens": "0", "x-ratelimit-reset-tokens": "1s"},
    )
    assert detect_rate_limit_type(tpm_err, {"x-ratelimit-remaining-tokens": "0"}) == "TPM"

    class AlwaysTpmClient:
        def __init__(self):
            self.calls = 0
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            self.calls += 1
            raise tpm_err

    with pytest.raises(GroqRateLimitExceeded) as exc_info:
        call_groq_with_rate_limit_handling(
            AlwaysTpmClient(),
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": "hi"}],
            tools=[],
            max_retries=2,
            sleep_fn=lambda _s: None,
        )
    assert exc_info.value.limit_type == "TPM"
    assert "token usage limit" in str(exc_info.value).lower()

    # 3. TPD detection + x-should-retry: false stops immediately without wasting retries
    tpd_err = Fake429Error(
        "Rate limit reached on tokens per day (TPD): Limit 200000, Used 199537, Requested 1412.",
        {"retry-after": "410", "x-should-retry": "false"},
    )
    assert detect_rate_limit_type(tpd_err, {"x-should-retry": "false"}) == "TPD"

    class AlwaysTpdClient:
        def __init__(self):
            self.calls = 0
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            self.calls += 1
            raise tpd_err

    tpd_client = AlwaysTpdClient()
    with pytest.raises(GroqRateLimitExceeded) as tpd_exc:
        call_groq_with_rate_limit_handling(
            tpd_client,
            model="openai/gpt-oss-120b",
            messages=[{"role": "user", "content": "hi"}],
            tools=[],
            max_retries=3,
            sleep_fn=lambda _s: None,
        )
    assert tpd_client.calls == 1  # Immediate clean stop on x-should-retry: false
    assert tpd_exc.value.limit_type == "TPD"
    assert "6m 50s" in str(tpd_exc.value)

    db = SessionLocal()
    try:
        orders_before = db.query(Order).count()
        pos_before = db.query(PurchaseOrder).count()
        conv = AIConversation(title="Exhausted Rate Limit Test")
        db.add(conv)
        db.commit()
        db.refresh(conv)

        # Monkeypatch sleep to 0 in orchestrator test by testing via rate_limiter exhaustion
        from app.agent import orchestrator as orch_mod
        orig_call = orch_mod.call_groq_with_rate_limit_handling

        def fast_call(*args, **kwargs):
            kwargs["sleep_fn"] = lambda _s: None
            return orig_call(*args, **kwargs)

        orch_mod.call_groq_with_rate_limit_handling = fast_call
        try:
            fail_res = run_agent_turn(
                db,
                conv,
                "Prepare a restock plan for all low-stock clothing products.",
                groq_client_override=AlwaysTpmClient(),
            )
        finally:
            orch_mod.call_groq_with_rate_limit_handling = orig_call

        assert fail_res["ok"] is False
        assert fail_res["rate_limited"] is True
        assert fail_res["preserved_command"] == "Prepare a restock plan for all low-stock clothing products."
        assert "No unconfirmed business changes were made" in fail_res["error"]
        assert db.query(Order).count() == orders_before
        assert db.query(PurchaseOrder).count() == pos_before
    finally:
        db.close()


def test_18_multilingual_pdfs_preferences_and_ai_routing(client, owner_headers):
    """Verify en/te/hi preferences, multilingual PDF generation with Unicode text, and Telugu/Hindi AI routing."""
    from pypdf import PdfReader
    from app.agent.rate_limiter import select_relevant_tools
    from app.agent.tools import AGENT_TOOLS
    from app.config import get_settings

    # 1. Language preferences switching en -> te -> hi -> en
    for lang in ("te", "hi", "en"):
        r = client.patch("/api/settings/preferences", headers=owner_headers, json={"language": lang})
        assert r.status_code == 200
        assert r.json()["language"] == lang
        assert client.get("/api/settings", headers=owner_headers).json()["language"] == lang

    # 2. Multilingual PDFs: invoice, payment receipt, quotation, purchase order, return receipt, report
    pdfs_dir = get_settings().pdfs_dir
    doc_cases = [
        ("invoice", "INV-1025", {"te": "ఇన్వాయిస్", "hi": "चालान", "en": "TAX INVOICE"}, "ORD-1025"),
        ("payment", "PAY-1001", {"te": "రసీదు", "hi": "रसीद", "en": "PAYMENT RECEIPT"}, "ORD-1025"),
        ("quotation", "QT-1001", {"te": "కొటేషన్", "hi": "कोटेशन", "en": "QUOTATION"}, "QT-1001"),
        ("purchase_order", "PO-1001", {"te": "సప్లయర్", "hi": "सप्लायर", "en": "PURCHASE ORDER"}, "PO-1001"),
        ("return", "RET-1001", {"te": "రిటర్న్", "hi": "वापसी", "en": "RETURN RECEIPT"}, "RET-1001"),
    ]
    for dtype, num, expected_words, preserved_id in doc_cases:
        for lang in ("en", "te", "hi"):
            resp = client.post(f"/api/documents/{dtype}/{num}/render?lang={lang}", headers=owner_headers)
            assert resp.status_code == 200, f"Failed {dtype} {num} {lang}: {resp.text}"
            pdf_url = resp.json()["pdf_url"]
            pdf_parts = pdf_url.rstrip("/").split("/")
            pdf_file = pdfs_dir / pdf_parts[-2] / pdf_parts[-1]
            assert pdf_file.exists()
            text = "\n".join(page.extract_text() or "" for page in PdfReader(str(pdf_file)).pages)
            assert preserved_id in text
            assert expected_words[lang] in text

    # Daily report PDF in Telugu and Hindi
    for lang in ("te", "hi", "en"):
        rep = client.post(f"/api/reports/generate-daily?lang={lang}", headers=owner_headers)
        assert rep.status_code == 200
        pdf_parts = rep.json()["pdf_url"].rstrip("/").split("/")
        pdf_file = pdfs_dir / pdf_parts[-2] / pdf_parts[-1]
        assert pdf_file.exists()

    # 3. Telugu / Tenglish / Hindi / Hinglish AI tool selection & response check
    for prompt in (
        "Blue Cotton Casual Shirt stock entha undhi?",
        "Naaku low-stock products anni list cheyyi.",
        "Blue Cotton Casual Shirt ka stock kitna hai?",
        "తక్కువ స్టాక్ చూపించు",
        "कम स्टॉक वाले प्रोडक्ट दिखाओ",
    ):
        sel, groups = select_relevant_tools(AGENT_TOOLS, prompt)
        names = [t["function"]["name"] for t in sel]
        assert "inventory" in groups
        assert "search_inventory" in names or "get_low_stock" in names

    # Verify Telugu & Hindi AI response turns preserve DB integrity & reply naturally
    db = SessionLocal()
    try:
        for prompt, reply_text in (
            ("Blue Cotton Casual Shirt stock entha undhi?", "Blue Cotton Casual Shirt ప్రస్తుత స్టాక్: M-18, L-14, XL-5."),
            ("Blue Cotton Casual Shirt ka stock kitna hai?", "Blue Cotton Casual Shirt का वर्तमान स्टॉक: M-18, L-14, XL-5 है।"),
        ):
            conv = AIConversation(title=prompt[:30])
            db.add(conv)
            db.commit()
            db.refresh(conv)
            fake = SimpleNamespace(
                chat=SimpleNamespace(
                    completions=SimpleNamespace(
                        create=lambda **kwargs: SimpleNamespace(
                            choices=[SimpleNamespace(message=SimpleNamespace(content=reply_text, tool_calls=[]))]
                        )
                    )
                )
            )
            res = run_agent_turn(db, conv, prompt, groq_client_override=fake)
            assert res["ok"] is True
            assert reply_text == res["reply"]
    finally:
        db.close()


def test_agent_prompt_restricts_answers_to_rk_fashion_business_scope(client):
    from app.agent.orchestrator import _build_system_prompt

    db = SessionLocal()
    try:
        prompt = _build_system_prompt(db, 0, [], set(), None)
        assert "Only help with RK Fashion World business operations and data" in prompt
        assert "public figures/actors" in prompt
        assert "do not answer the question or use tools to investigate it" in prompt
        assert "invite the owner to ask an in-scope question" in prompt
    finally:
        db.close()


def test_agent_tool_results_produce_structured_product_and_summary_cards():
    from app.agent.orchestrator import _extract_structured_cards

    cards = _extract_structured_cards([
        {
            "tool": "search_products",
            "result": {
                "count": 1,
                "products": [{
                    "name": "Blue Cotton Casual Shirt",
                    "sku_prefix": "D000002-RK-MCS",
                    "category": "Men's Clothing",
                    "collection": "Heritage Cotton Edit",
                    "image_url": "/uploads/products/casual-shirt.jpg",
                    "retail_price": 799,
                    "wholesale_price": 450,
                    "total_stock": 37,
                    "variants": [{"sku": "D000002-RK-MCS-BLU-M", "size": "M", "color": "Blue", "stock_qty": 18}],
                }],
            },
        },
        {
            "tool": "get_sales_summary",
            "result": {
                "period": "today",
                "period_sales": 3494,
                "period_orders_count": 1,
                "estimated_profit": 1200,
                "outstanding_payments": 250,
                "total_available_stock": 400,
                "low_stock_count": 4,
                "best_sellers": [{"product_name": "Blue Cotton Casual Shirt", "units_sold": 2, "revenue": 1598}],
            },
        },
        {
            "tool": "calculate_order_price",
            "result": {
                "final_amount": 1350,
                "estimated_cost": 900,
                "estimated_profit": 450,
                "profit_margin_percent": 33.33,
                "items": [{"product_name": "Blue Cotton Casual Shirt", "quantity": 3, "unit_price": 450, "line_total": 1350}],
            },
        },
        {
            "tool": "get_business_alerts",
            "result": {
                "alerts": [{
                    "alert_key": "low-stock:1",
                    "title": "Low stock",
                    "severity": "warning",
                    "message": "Four variants need review.",
                }],
            },
        },
    ])

    assert cards["product_cards"][0]["image_url"] == "/uploads/products/casual-shirt.jpg"
    assert cards["product_cards"][0]["variants"][0]["stock_qty"] == 18
    assert {item["label"] for item in cards["summary_cards"]} >= {
        "Today's sales", "Orders", "Estimated profit", "Outstanding payments",
    }
    assert cards["tables"][0]["title"] == "Best-selling products"
    assert cards["alerts"][0]["severity"] == "warning"
    assert {"Quoted total", "Profit margin"} <= {item["label"] for item in cards["summary_cards"]}
    assert next(item for item in cards["summary_cards"] if item["label"] == "Profit margin")["format"] == "text"


def test_z_multi_owner_registration_recovery_and_data_isolation(client, owner_headers, monkeypatch):
    import app.routers.auth_router as auth_router_module

    delivered_tokens = []

    def capture_token(_owner, token, purpose):
        delivered_tokens.append((purpose, token))

    monkeypatch.setattr(auth_router_module, "_send_email_or_503", capture_token)
    registration = client.post(
        "/api/auth/register",
        json={
            "owner_name": "Asha Rao",
            "shop_name": "Asha Clothing",
            "email": "asha.owner@example.com",
            "phone_number": "+91 98765 43210",
            "password": "SecureOwnerPass2026!",
            "confirm_password": "SecureOwnerPass2026!",
        },
    )
    assert registration.status_code == 201
    owner = registration.json()["owner"]
    assert owner["owner_id"]
    assert owner["business_id"]

    assert client.post(
        "/api/auth/login",
        json={"identifier": owner["email"], "password": "SecureOwnerPass2026!"},
    ).status_code == 403
    assert delivered_tokens[0][0] == "verify_email"
    verification = client.post("/api/auth/verify-email", json={"token": delivered_tokens[0][1]})
    assert verification.status_code == 200

    login = client.post(
        "/api/auth/login",
        json={"identifier": owner["email"], "password": "SecureOwnerPass2026!"},
    )
    assert login.status_code == 200
    new_owner_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    profile = client.get("/api/auth/me", headers=new_owner_headers)
    assert profile.status_code == 200
    assert profile.json()["business_name"] == "Asha Clothing"
    assert profile.json()["is_email_verified"] is True

    updated_profile = client.patch(
        "/api/auth/me",
        headers=new_owner_headers,
        json={
            "full_name": "Asha Rao Updated",
            "business_name": "Asha Clothing Studio",
            "email": owner["email"],
            "phone_number": "+91 98765 43211",
        },
    )
    assert updated_profile.status_code == 200
    assert updated_profile.json()["owner"]["full_name"] == "Asha Rao Updated"
    assert updated_profile.json()["owner"]["business_name"] == "Asha Clothing Studio"
    assert client.get("/api/settings", headers=new_owner_headers).json()["business_name"] == "Asha Clothing Studio"
    assert client.get("/api/auth/me", headers=owner_headers).json()["full_name"] != "Asha Rao Updated"

    email_update = client.patch(
        "/api/auth/me",
        headers=new_owner_headers,
        json={
            "full_name": "Asha Rao Updated",
            "business_name": "Asha Clothing Studio",
            "email": "asha.updated@example.com",
            "phone_number": "+91 98765 43211",
        },
    )
    assert email_update.status_code == 200
    assert email_update.json()["email_verification_required"] is True
    assert email_update.json()["owner"]["is_email_verified"] is False
    assert client.get("/api/auth/me", headers=new_owner_headers).status_code == 401
    assert client.post(
        "/api/auth/login",
        json={"identifier": "asha.updated@example.com", "password": "SecureOwnerPass2026!"},
    ).status_code == 403
    assert delivered_tokens[-1][0] == "verify_email"
    assert client.post("/api/auth/verify-email", json={"token": delivered_tokens[-1][1]}).status_code == 200
    owner["email"] = "asha.updated@example.com"
    updated_email_login = client.post(
        "/api/auth/login",
        json={"identifier": owner["email"], "password": "SecureOwnerPass2026!"},
    )
    assert updated_email_login.status_code == 200
    new_owner_headers = {"Authorization": f"Bearer {updated_email_login.json()['access_token']}"}

    changed_password = client.post(
        "/api/auth/change-password",
        headers=new_owner_headers,
        json={
            "current_password": "SecureOwnerPass2026!",
            "new_password": "ChangedOwnerPass2026!",
            "confirm_password": "ChangedOwnerPass2026!",
        },
    )
    assert changed_password.status_code == 200
    assert client.post(
        "/api/auth/change-password",
        headers=new_owner_headers,
        json={
            "current_password": "SecureOwnerPass2026!",
            "new_password": "AnotherOwnerPass2026!",
            "confirm_password": "AnotherOwnerPass2026!",
        },
    ).status_code == 400

    products = client.get("/api/products", headers=new_owner_headers)
    assert products.status_code == 200
    product_rows = products.json()["products"]
    assert len(product_rows) == len(DEMO_PRODUCTS)
    assert len({product["image_url"] for product in product_rows}) == len(DEMO_PRODUCTS)
    assert len({product["category"] for product in product_rows}) == 7
    assert len({product["collection"] for product in product_rows}) == 4
    assert all(product["sku_prefix"].startswith(f"D{owner['id']:06d}-") for product in product_rows)
    owner_prefix = f"D{owner['id']:06d}"
    legacy_products = client.get("/api/products", headers=owner_headers).json()["products"]
    assert legacy_products
    assert not {product["sku_prefix"] for product in products.json()["products"]} & {
        product["sku_prefix"] for product in legacy_products
    }
    inventory = client.get("/api/inventory", headers=new_owner_headers)
    orders = client.get("/api/orders", headers=new_owner_headers)
    billing = client.get("/api/billing", headers=new_owner_headers)
    suppliers = client.get("/api/suppliers", headers=new_owner_headers)
    returns = client.get("/api/returns", headers=new_owner_headers)
    reports = client.get("/api/reports", headers=new_owner_headers)
    activity = client.get("/api/activity", headers=new_owner_headers)
    assert all(response.status_code == 200 for response in (
        inventory, orders, billing, suppliers, returns, reports, activity,
    ))
    assert len(inventory.json()["variants"]) == sum(len(product[-1]) for product in DEMO_PRODUCTS)
    assert len({variant["sku"] for variant in inventory.json()["variants"]}) == len(inventory.json()["variants"])
    assert len(orders.json()["orders"]) == 4
    assert len(billing.json()["quotations"]) == 4
    assert any(quotation["has_stock_warning"] for quotation in billing.json()["quotations"])
    assert len(billing.json()["invoices"]) == 4
    assert len(billing.json()["payments"]) == 4
    assert len(suppliers.json()["suppliers"]) == 3
    assert len(suppliers.json()["purchase_orders"]) == 4
    assert len(returns.json()["returns"]) == 1
    assert len(returns.json()["exchanges"]) == 1
    assert len(reports.json()["reports"]) == 1
    assert reports.json()["reports"][0]["summary"]["total_products"] == len(DEMO_PRODUCTS)
    assert len(reports.json()["alerts"]) >= 3
    assert any("DEMO DATA" in task["instruction"] for task in activity.json()["tasks"])
    dashboard = client.get("/api/dashboard/overview", headers=new_owner_headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["metrics"]["total_products"] == len(DEMO_PRODUCTS)
    assert dashboard.json()["metrics"]["period_sales"] == 6692.0
    assert dashboard.json()["active_alert_count"] >= 3
    assert all(not order["order_number"].startswith(owner_prefix) for order in client.get(
        "/api/orders", headers=owner_headers
    ).json()["orders"])
    assert all(not report["report_number"].startswith(owner_prefix) for report in client.get(
        "/api/reports", headers=owner_headers
    ).json()["reports"])
    assert all(not invoice["invoice_number"].startswith(owner_prefix) for invoice in client.get(
        "/api/billing", headers=owner_headers
    ).json()["invoices"])

    from app.tenant_demo import seed_owner_demo_data

    demo_owner = SessionLocal()
    try:
        registered_owner = demo_owner.query(BusinessOwner).filter(BusinessOwner.id == owner["id"]).one()
        with tenant_scope(owner["id"]):
            product_count = demo_owner.query(Product).count()
            seed_owner_demo_data(demo_owner, registered_owner)
            assert demo_owner.query(Product).count() == product_count
            for tenant_order in demo_owner.query(Order).all():
                assert round(sum(item.line_total for item in tenant_order.items), 2) == tenant_order.subtotal
                assert tenant_order.total_amount == round(tenant_order.subtotal - tenant_order.discount_amount, 2)
                assert round(sum(payment.amount for payment in tenant_order.payments), 2) == tenant_order.paid_amount
                assert tenant_order.invoice.total_amount == tenant_order.total_amount
            for quotation in demo_owner.query(Quotation).all():
                assert round(sum(item.line_total for item in quotation.items), 2) == quotation.subtotal
                assert quotation.total_amount == round(quotation.subtotal - quotation.discount_amount, 2)
            for purchase_order in demo_owner.query(PurchaseOrder).all():
                assert round(sum(item.line_total for item in purchase_order.items), 2) == purchase_order.total_amount
    finally:
        demo_owner.close()

    new_conversation = client.post("/api/agent/conversations", headers=new_owner_headers)
    assert new_conversation.status_code == 200
    new_conversation_id = new_conversation.json()["id"]
    owner_conversations = client.get(
        "/api/agent/conversations", headers=new_owner_headers
    ).json()
    assert new_conversation_id in [item["id"] for item in owner_conversations]
    assert new_conversation_id not in [item["id"] for item in client.get(
        "/api/agent/conversations", headers=owner_headers
    ).json()]

    upload = client.post(
        "/api/agent/upload",
        headers=new_owner_headers,
        files={"file": ("tenant-note.txt", b"private upload", "text/plain")},
    )
    assert upload.status_code == 200
    file_url = upload.json()["url"]
    assert client.get(file_url, headers=new_owner_headers).status_code == 200
    assert client.get(file_url, headers=owner_headers).status_code == 404

    forgotten = client.post("/api/auth/forgot-password", json={"email": owner["email"]})
    assert forgotten.status_code == 202
    assert delivered_tokens[-1][0] == "reset_password"
    reset = client.post(
        "/api/auth/reset-password",
        json={
            "token": delivered_tokens[-1][1],
            "password": "UpdatedOwnerPass2026!",
            "confirm_password": "UpdatedOwnerPass2026!",
        },
    )
    assert reset.status_code == 200
    assert client.get("/api/settings", headers=new_owner_headers).status_code == 401

    updated_login = client.post(
        "/api/auth/login",
        json={"identifier": owner["email"], "password": "UpdatedOwnerPass2026!"},
    )
    assert updated_login.status_code == 200
    updated_headers = {"Authorization": f"Bearer {updated_login.json()['access_token']}"}
    assert client.post("/api/auth/logout", headers=updated_headers).status_code == 200
    assert client.get("/api/settings", headers=updated_headers).status_code == 401


def test_auth_email_failure_logs_diagnostics_without_secrets(monkeypatch, caplog):
    from fastapi import HTTPException
    import app.routers.auth_router as auth_router_module

    username_secret = "owner.smtp@example.com"
    password_secret = "test-app-password"
    settings = SimpleNamespace(
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username=username_secret,
        smtp_password=password_secret,
        smtp_from_email=username_secret,
        smtp_use_tls=True,
    )

    def fail_sending_email(_owner, _token, _purpose):
        response = f"Rejected credentials {username_secret} {password_secret}"
        raise smtplib.SMTPAuthenticationError(535, response.encode("utf-8"))

    monkeypatch.setattr(auth_router_module, "get_settings", lambda: settings)
    monkeypatch.setattr(auth_router_module, "_send_owner_email", fail_sending_email)

    with caplog.at_level(logging.ERROR, logger=auth_router_module.__name__):
        with pytest.raises(HTTPException) as error:
            auth_router_module._send_email_or_503(
                SimpleNamespace(id=21),
                "verification-token-must-not-be-logged",
                "verify_email",
            )

    assert error.value.status_code == 503
    assert error.value.detail == "Authentication email could not be delivered. Please try again later."
    assert "SMTPAuthenticationError" in caplog.text
    assert "Rejected credentials [REDACTED] [REDACTED]" in caplog.text
    assert username_secret not in caplog.text
    assert password_secret not in caplog.text
    assert "verification-token-must-not-be-logged" not in caplog.text


def test_gmail_app_password_display_spaces_are_removed(monkeypatch):
    import app.email_service as email_service

    username = "owner.smtp@example.com"
    settings = SimpleNamespace(
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username=username,
        smtp_password="abcd efgh ijkl mnop",
        smtp_from_email=username,
        smtp_use_tls=True,
    )
    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    monkeypatch.setattr(email_service, "get_settings", lambda: settings)
    monkeypatch.setattr(email_service.smtplib, "SMTP", lambda *_args, **_kwargs: smtp)

    email_service.send_auth_email("recipient@example.com", "Subject", "Body")

    smtp.starttls.assert_called_once()
    smtp.login.assert_called_once_with(username, "abcdefghijklmnop")
    smtp.send_message.assert_called_once()


def test_verification_email_uses_configured_frontend_base_url(monkeypatch):
    import app.routers.auth_router as auth_router_module

    delivered = []
    configured_base = "https://frontend.example.invalid/"
    monkeypatch.setattr(
        auth_router_module,
        "get_settings",
        lambda: SimpleNamespace(
            frontend_base_url=configured_base,
            auth_token_expire_minutes=30,
        ),
    )
    monkeypatch.setattr(
        auth_router_module,
        "send_auth_email",
        lambda *args: delivered.append(args),
    )
    owner = SimpleNamespace(
        email="owner@example.invalid",
        full_name="Test Owner",
        business_name="Test Shop",
    )

    auth_router_module._send_owner_email(owner, "test-token", "verify_email")

    assert len(delivered) == 1
    assert f"{configured_base.rstrip('/')}/verify-email?token=test-token" in delivered[0][2]

