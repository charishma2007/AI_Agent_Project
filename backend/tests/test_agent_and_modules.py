"""Comprehensive automated tests covering Functional Tests 1-15."""

import json
import os
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.agent.action_executor import confirm_pending_action
from app.agent.orchestrator import run_agent_turn
from app.agent.tools import execute_tool
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import AIConversation, Order, Product, ProductVariant, PurchaseOrder, Quotation
from app.seed import seed_database
from app.services.monitoring_service import generate_business_report, run_business_monitoring_scan


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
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


def test_15_owner_only_and_auth_protection(client):
    # Unauthenticated access to business endpoints must fail
    assert client.get("/api/inventory").status_code == 401
    assert client.get("/api/orders").status_code == 401
    # No customer registration, shopping cart, or checkout routes exist
    assert client.post("/api/auth/register", json={}).status_code in {404, 405}
    assert client.get("/api/cart").status_code == 404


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

