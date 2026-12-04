"""Groq-compatible tool schemas and validated backend tool dispatcher for the Central AI Agent."""

import base64
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session, joinedload

from app.agent.action_executor import (
    cancel_pending_action,
    confirm_pending_action,
    create_pending_action,
    get_latest_pending_action,
)
from app.config import get_settings
from app.database import current_tenant_owner_id
from app.models import (
    BusinessSettings,
    Order,
    Product,
    ProductVariant,
    PurchaseOrder,
    Quotation,
    Supplier,
    SupplierProduct,
)
from app.services.inventory_service import (
    check_stock,
    generate_restock_report,
    get_low_stock,
    get_unsold_stock,
    search_inventory,
)
from app.services.monitoring_service import (
    analyze_unsold_inventory,
    generate_business_report,
    generate_recommendations,
    get_business_alerts,
    get_sales_summary,
)
from app.services.order_billing_service import (
    calculate_order_price,
    calculate_profit_margin,
    execute_generate_invoice,
    find_customer,
    get_pending_orders,
    get_pending_payments,
)
from app.services.product_service import search_products
from app.services.supplier_return_service import (
    check_return_eligibility,
    compare_suppliers,
    find_supplier,
    get_pending_purchase_orders,
    prepare_restock_plan_data,
)


def _tool(name: str, description: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": parameters,
        },
    }


def _opt_str(description: Optional[str] = None) -> Dict[str, Any]:
    s: Dict[str, Any] = {"type": ["string", "null"]}
    if description:
        s["description"] = description
    return s


def _opt_int(description: Optional[str] = None) -> Dict[str, Any]:
    s: Dict[str, Any] = {"type": ["integer", "null"]}
    if description:
        s["description"] = description
    return s


def _opt_num(description: Optional[str] = None) -> Dict[str, Any]:
    s: Dict[str, Any] = {"type": ["number", "null"]}
    if description:
        s["description"] = description
    return s


def _opt_bool(description: Optional[str] = None) -> Dict[str, Any]:
    s: Dict[str, Any] = {"type": ["boolean", "null"]}
    if description:
        s["description"] = description
    return s


def _opt_enum(values: List[str], description: Optional[str] = None) -> Dict[str, Any]:
    s: Dict[str, Any] = {"anyOf": [{"type": "string", "enum": values}, {"type": "null"}]}
    if description:
        s["description"] = description
    return s


def _opt_array(item_schema: Dict[str, Any], description: Optional[str] = None) -> Dict[str, Any]:
    s: Dict[str, Any] = {"anyOf": [{"type": "array", "items": item_schema}, {"type": "null"}]}
    if description:
        s["description"] = description
    return s


def _clean_str(val: Any, default: Optional[str] = None) -> Optional[str]:
    if val is None:
        return default
    s = str(val).strip()
    return s if s else default


def _clean_int(val: Any, default: Optional[int] = None) -> Optional[int]:
    if val is None or val == "":
        return default
    return int(val)


def _clean_float(val: Any, default: Optional[float] = None) -> Optional[float]:
    if val is None or val == "":
        return default
    return float(val)


AGENT_TOOLS: List[Dict[str, Any]] = [
    # --- Inventory ---
    _tool(
        "search_inventory",
        "Search clothing inventory variants by product name, SKU, size, color, status ('In Stock', 'Low Stock', 'Out of Stock'), or category. Omit or pass null for filters not specified.",
        {
            "type": "object",
            "properties": {
                "query": _opt_str("Product name, keyword, or SKU"),
                "size": _opt_str("Size filter e.g. M, L, XL, 32"),
                "color": _opt_str("Color filter e.g. Blue, Ivory"),
                "status": _opt_str("In Stock | Low Stock | Out of Stock"),
                "category": _opt_str("Category name filter"),
            },
        },
    ),
    _tool(
        "check_stock",
        "Check exact stock availability for a product or variant. If size, color, or required_qty are not specified by the owner, pass null or omit them to return all available variants and quantities.",
        {
            "type": "object",
            "properties": {
                "product_query": _opt_str("Product name, type, or SKU"),
                "size": _opt_str("Optional size e.g. M, L, XL"),
                "color": _opt_str("Optional color e.g. Blue, Ivory"),
                "required_qty": _opt_int("Optional requested quantity to validate sufficiency against"),
            },
        },
    ),
    _tool(
        "prepare_stock_update",
        "Prepare a consolidated stock update confirmation card for one or more variants. Always use this before changing inventory.",
        {
            "type": "object",
            "properties": {
                "updates": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "variant_id": {"type": "integer"},
                            "mode": {"type": "string", "enum": ["add", "remove", "set"]},
                            "quantity": {"type": "integer"},
                            "reason": _opt_str(),
                            "new_low_threshold": _opt_int(),
                            "new_target_qty": _opt_int(),
                        },
                        "required": ["variant_id", "mode", "quantity"],
                    },
                },
                "summary": {"type": "string"},
            },
            "required": ["updates", "summary"],
        },
    ),
    _tool(
        "get_low_stock",
        "Retrieve all low-stock and out-of-stock clothing variants with recommended restock quantities.",
        {
            "type": "object",
            "properties": {"category_filter": _opt_str("Optional product keyword or category name filter")},
        },
    ),
    _tool(
        "get_unsold_stock",
        "Retrieve variants unsold beyond the configured threshold days.",
        {
            "type": "object",
            "properties": {"days": _opt_int("Optional threshold days override")},
        },
    ),
    _tool(
        "generate_restock_report",
        "Calculate replenishment quantities and estimated purchase costs for low-stock products.",
        {
            "type": "object",
            "properties": {"product_filter": _opt_str("Optional product or category filter")},
        },
    ),

    # --- Products & Collections ---
    _tool(
        "search_products",
        "Search products in the catalog by name, category, or collection.",
        {
            "type": "object",
            "properties": {
                "query": _opt_str(),
                "category": _opt_str(),
                "collection": _opt_str(),
            },
        },
    ),
    _tool(
        "analyze_product_image",
        "Inspect an uploaded clothing image file (if vision is available) for visible garment style/color attributes. Never guesses price, cost, size, or stock.",
        {
            "type": "object",
            "properties": {
                "image_url": {"type": "string", "description": "Uploaded image URL e.g. /uploads/attachments/..."},
                "owner_notes": _opt_str(),
            },
            "required": ["image_url"],
        },
    ),
    _tool(
        "prepare_product_creation",
        "Prepare a confirmation card to create a new product with variants, prices, cost, and optional uploaded image.",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "category": {"type": "string"},
                "collection": _opt_str(),
                "description": _opt_str(),
                "retail_price": {"type": "number"},
                "wholesale_price": {"type": "number"},
                "purchase_cost": _opt_num(),
                "min_wholesale_qty": _opt_int(),
                "image_url": _opt_str(),
                "variants": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "size": {"type": "string"},
                            "color": _opt_str(),
                            "stock_qty": {"type": "integer"},
                        },
                        "required": ["size", "stock_qty"],
                    },
                },
            },
            "required": ["name", "category", "retail_price", "wholesale_price", "variants"],
        },
    ),
    _tool(
        "prepare_collection_creation",
        "Prepare a confirmation card to create a clothing collection and its products together.",
        {
            "type": "object",
            "properties": {
                "collection_name": {"type": "string"},
                "season": _opt_str(),
                "description": _opt_str(),
                "products": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "category": {"type": "string"},
                            "retail_price": {"type": "number"},
                            "wholesale_price": {"type": "number"},
                            "purchase_cost": _opt_num(),
                            "image_url": _opt_str(),
                            "variants": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "size": {"type": "string"},
                                        "color": _opt_str(),
                                        "stock_qty": {"type": "integer"},
                                    },
                                    "required": ["size", "stock_qty"],
                                },
                            },
                        },
                        "required": ["name", "category", "retail_price", "wholesale_price", "variants"],
                    },
                },
            },
            "required": ["collection_name", "products"],
        },
    ),
    _tool(
        "prepare_product_update",
        "Prepare a confirmation card to update an existing product's metadata or active status.",
        {
            "type": "object",
            "properties": {
                "product_id": {"type": "integer"},
                "name": _opt_str(),
                "category": _opt_str(),
                "collection": _opt_str(),
                "description": _opt_str(),
                "retail_price": _opt_num(),
                "wholesale_price": _opt_num(),
                "purchase_cost": _opt_num(),
                "is_active": _opt_bool(),
            },
            "required": ["product_id"],
        },
    ),
    _tool(
        "prepare_bulk_price_update",
        "Prepare a confirmation card for bulk updating retail/wholesale prices across matching products.",
        {
            "type": "object",
            "properties": {
                "product_ids": {"type": "array", "items": {"type": "integer"}},
                "retail_delta": _opt_num(),
                "wholesale_delta": _opt_num(),
                "retail_percent": _opt_num(),
                "wholesale_percent": _opt_num(),
                "reason": _opt_str(),
            },
            "required": ["product_ids"],
        },
    ),

    # --- Customers, Orders & Billing ---
    _tool(
        "find_customer",
        "Find internal retail or wholesale customers by name, business name, phone, or code.",
        {
            "type": "object",
            "properties": {
                "query": _opt_str(),
                "customer_type": _opt_enum(["retail", "wholesale"]),
            },
        },
    ),
    _tool(
        "prepare_customer_creation",
        "Prepare confirmation to add an internal retail or wholesale customer record.",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "phone": _opt_str(),
                "email": _opt_str(),
                "customer_type": {"type": "string", "enum": ["retail", "wholesale"]},
                "business_name": _opt_str(),
                "address": _opt_str(),
            },
            "required": ["name", "customer_type"],
        },
    ),
    _tool(
        "calculate_order_price",
        "Deterministically compute retail/wholesale pricing, bulk discounts, profit, and stock sufficiency for items.",
        {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "variant_id": {"type": "integer"},
                            "quantity": {"type": "integer"},
                        },
                        "required": ["variant_id", "quantity"],
                    },
                },
                "mode": _opt_enum(["retail", "wholesale"]),
                "custom_discount_percent": _opt_num(),
            },
            "required": ["items"],
        },
    ),
    _tool(
        "calculate_profit_margin",
        "Calculate unit and total profit margin for a product in retail or wholesale mode.",
        {
            "type": "object",
            "properties": {
                "product_id": {"type": "integer"},
                "mode": _opt_enum(["retail", "wholesale"]),
                "quantity": _opt_int(),
            },
            "required": ["product_id"],
        },
    ),
    _tool(
        "prepare_order",
        "Validate stock and prepare an order + invoice confirmation card. Rejects if stock is insufficient and reports exact shortage.",
        {
            "type": "object",
            "properties": {
                "customer_id": {"type": "integer"},
                "order_type": _opt_enum(["retail", "wholesale"]),
                "paid_amount": _opt_num(),
                "payment_method": _opt_str(),
                "discount_percent": _opt_num(),
                "notes": _opt_str(),
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "variant_id": {"type": "integer"},
                            "quantity": {"type": "integer"},
                        },
                        "required": ["variant_id", "quantity"],
                    },
                },
            },
            "required": ["customer_id", "items"],
        },
    ),
    _tool(
        "get_pending_orders",
        "List orders that are Pending, Confirmed, Processing, or Ready for Pickup.",
        {
            "type": "object",
            "properties": {"customer_query": _opt_str()},
        },
    ),
    _tool(
        "prepare_order_status_update",
        "Prepare confirmation to update an order status or cancel an order (which restores stock once).",
        {
            "type": "object",
            "properties": {
                "order_number": {"type": "string"},
                "new_status": {"type": "string", "enum": ["Pending", "Confirmed", "Processing", "Ready for Pickup", "Completed", "Cancelled"]},
                "reason": _opt_str(),
            },
            "required": ["order_number", "new_status"],
        },
    ),
    _tool(
        "prepare_quotation",
        "Prepare a confirmation card for a wholesale or retail quotation (never deducts stock; warns if stock is short).",
        {
            "type": "object",
            "properties": {
                "customer_id": {"type": "integer"},
                "order_type": _opt_enum(["retail", "wholesale"]),
                "discount_percent": _opt_num(),
                "notes": _opt_str(),
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "variant_id": {"type": "integer"},
                            "quantity": {"type": "integer"},
                        },
                        "required": ["variant_id", "quantity"],
                    },
                },
            },
            "required": ["customer_id", "items"],
        },
    ),
    _tool(
        "prepare_convert_quotation_to_order",
        "Revalidate stock and prepare confirmation to convert an existing quotation into a confirmed order + invoice.",
        {
            "type": "object",
            "properties": {"quotation_number": {"type": "string"}},
            "required": ["quotation_number"],
        },
    ),
    _tool(
        "generate_invoice",
        "Generate or retrieve the PDF invoice for an existing confirmed order without deducting stock.",
        {
            "type": "object",
            "properties": {"order_number": {"type": "string"}},
            "required": ["order_number"],
        },
    ),
    _tool(
        "prepare_record_payment",
        "Prepare confirmation to record an owner-verified customer payment towards an order.",
        {
            "type": "object",
            "properties": {
                "order_number": {"type": "string"},
                "amount": {"type": "number"},
                "payment_method": _opt_str(),
                "reference_note": _opt_str(),
            },
            "required": ["order_number", "amount"],
        },
    ),
    _tool(
        "get_pending_payments",
        "List all orders with unpaid or partial outstanding balances and overdue flags.",
        {"type": "object", "properties": {}},
    ),

    # --- Suppliers & Restocking ---
    _tool(
        "find_supplier",
        "Search recorded suppliers and their supplied products.",
        {
            "type": "object",
            "properties": {"query": _opt_str()},
        },
    ),
    _tool(
        "prepare_supplier_creation",
        "Prepare confirmation to add a new supplier record.",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "contact_person": _opt_str(),
                "phone": _opt_str(),
                "email": _opt_str(),
                "address": _opt_str(),
                "lead_time_days": _opt_int(),
            },
            "required": ["name"],
        },
    ),
    _tool(
        "compare_suppliers",
        "Compare recorded supplier prices, MOQ, and lead time for purchasing a product.",
        {
            "type": "object",
            "properties": {
                "product_query": {"type": "string"},
                "quantity": _opt_int("Optional purchase quantity, defaults to 50"),
            },
            "required": ["product_query"],
        },
    ),
    _tool(
        "prepare_restock_plan",
        "Scan low-stock products, match lowest-cost suppliers, and compute replenishment plan.",
        {
            "type": "object",
            "properties": {"filter": _opt_str()},
        },
    ),
    _tool(
        "prepare_purchase_order",
        "Prepare confirmation to create a supplier purchase order + PDF (does not increase stock until received).",
        {
            "type": "object",
            "properties": {
                "supplier_id": {"type": "integer"},
                "notes": _opt_str(),
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "variant_id": {"type": "integer"},
                            "quantity": {"type": "integer"},
                            "unit_cost": _opt_num(),
                        },
                        "required": ["variant_id", "quantity"],
                    },
                },
            },
            "required": ["supplier_id", "items"],
        },
    ),
    _tool(
        "get_pending_purchase_orders",
        "List pending, partially received, and overdue supplier purchase orders.",
        {"type": "object", "properties": {}},
    ),
    _tool(
        "prepare_stock_receipt",
        "Prepare confirmation to record physically received stock for a purchase order and update inventory.",
        {
            "type": "object",
            "properties": {
                "po_number": {"type": "string"},
                "notes": _opt_str(),
            },
            "required": ["po_number"],
        },
    ),

    # --- Returns & Exchanges ---
    _tool(
        "check_return_eligibility",
        "Check whether an order or specific order item is eligible for return or exchange under policy rules. Omit or pass null for variant_id to inspect all items in the order.",
        {
            "type": "object",
            "properties": {
                "order_number": {"type": "string"},
                "variant_id": _opt_int("Optional variant ID; omit or pass null to check all items on the order"),
                "quantity": _opt_int(),
            },
            "required": ["order_number"],
        },
    ),
    _tool(
        "prepare_return",
        "Prepare confirmation for a product return (specifying RESELLABLE or DAMAGED condition).",
        {
            "type": "object",
            "properties": {
                "order_number": {"type": "string"},
                "variant_id": {"type": "integer"},
                "quantity": {"type": "integer"},
                "condition": {"type": "string", "enum": ["RESELLABLE", "DAMAGED"]},
                "reason": _opt_str(),
            },
            "required": ["order_number", "variant_id", "quantity", "condition"],
        },
    ),
    _tool(
        "prepare_exchange",
        "Prepare confirmation for a product exchange (validates original order, replacement stock, condition, and price difference).",
        {
            "type": "object",
            "properties": {
                "order_number": {"type": "string"},
                "original_variant_id": {"type": "integer"},
                "replacement_variant_id": {"type": "integer"},
                "quantity": {"type": "integer"},
                "returned_condition": {"type": "string", "enum": ["RESELLABLE", "DAMAGED"]},
                "reason": _opt_str(),
            },
            "required": ["order_number", "original_variant_id", "replacement_variant_id", "quantity", "returned_condition"],
        },
    ),

    # --- Analytics, Reports, Settings & Approvals ---
    _tool(
        "get_sales_summary",
        "Get live sales, revenue, profit, orders, stock, and payment metrics for today, weekly, or monthly.",
        {
            "type": "object",
            "properties": {"period": _opt_enum(["today", "weekly", "monthly"])},
        },
    ),
    _tool(
        "generate_business_report",
        "Generate a complete business report with downloadable PDF and CSV files.",
        {
            "type": "object",
            "properties": {"report_type": _opt_enum(["DAILY", "WEEKLY", "MONTHLY"])},
        },
    ),
    _tool(
        "analyze_unsold_inventory",
        "Analyze products unsold beyond threshold days and suggest clearance discounts.",
        {
            "type": "object",
            "properties": {"days": _opt_int()},
        },
    ),
    _tool(
        "get_business_alerts",
        "Retrieve active automated operational alerts across stock, orders, suppliers, and payments.",
        {"type": "object", "properties": {}},
    ),
    _tool(
        "generate_recommendations",
        "Generate actionable AI recommendations from current database anomalies.",
        {"type": "object", "properties": {}},
    ),
    _tool(
        "prepare_update_business_settings",
        "Prepare confirmation to update business configuration rules such as low-stock threshold, target stock, wholesale discounts, return window, or unsold days.",
        {
            "type": "object",
            "properties": {
                "mode": _opt_enum(["retail", "wholesale"]),
                "default_low_stock_threshold": _opt_int(),
                "default_target_stock": _opt_int(),
                "wholesale_tier1_qty": _opt_int(),
                "wholesale_tier1_discount": _opt_num(),
                "wholesale_tier2_qty": _opt_int(),
                "wholesale_tier2_discount": _opt_num(),
                "default_moq": _opt_int(),
                "return_window_days": _opt_int(),
                "exchange_window_days": _opt_int(),
                "unsold_days_threshold": _opt_int(),
                "daily_report_hour": _opt_int(),
                "daily_report_minute": _opt_int(),
            },
        },
    ),
    _tool(
        "confirm_pending_action",
        "Execute the pending action awaiting approval when the owner confirms via natural language (e.g. 'Yes, proceed', 'Confirm it').",
        {
            "type": "object",
            "properties": {"action_token": {"type": "string"}},
            "required": ["action_token"],
        },
    ),
    _tool(
        "cancel_pending_action",
        "Cancel the pending action awaiting approval when the owner declines.",
        {
            "type": "object",
            "properties": {"action_token": {"type": "string"}},
            "required": ["action_token"],
        },
    ),
    _tool(
        "get_latest_pending_action",
        "Retrieve the latest pending action awaiting owner approval in this conversation.",
        {"type": "object", "properties": {}},
    ),
]


def _analyze_image_with_groq(image_url: str, owner_notes: str = "") -> Dict[str, Any]:
    settings = get_settings()
    rel = image_url.lstrip("/")
    if rel.startswith("api/agent/uploads/"):
        parts = Path(rel).parts
        owner_id = current_tenant_owner_id()
        if len(parts) != 5 or not parts[3].isdigit() or int(parts[3]) != owner_id:
            return {"vision_used": False, "note": "The uploaded image is not available in this business workspace."}
        filename = Path(parts[4]).name
        if filename != parts[4]:
            return {"vision_used": False, "note": "The uploaded image path is invalid."}
        local_path = settings.uploads_dir / "attachments" / str(owner_id) / filename
    elif rel.startswith("uploads/"):
        if rel.startswith("uploads/attachments/") and current_tenant_owner_id() != 1:
            return {"vision_used": False, "note": "The uploaded image is not available in this business workspace."}
        rel = rel[len("uploads/"):]
        local_path = settings.uploads_dir / rel
    else:
        local_path = settings.uploads_dir / rel
    if not local_path.exists():
        return {"vision_used": False, "note": f"Uploaded image path {image_url} saved; file inspection unavailable."}

    suffix = local_path.suffix.lower()
    if suffix not in {".png", ".jpg", ".jpeg", ".webp"} or not settings.groq_api_key:
        return {
            "vision_used": False,
            "image_url": image_url,
            "note": "Using uploaded image URL with owner description. Vision model not invoked; no prices, sizes, costs, or stock were guessed.",
        }

    try:
        from groq import Groq
        mime = "image/png" if suffix == ".png" else ("image/webp" if suffix == ".webp" else "image/jpeg")
        b64 = base64.b64encode(local_path.read_bytes()).decode("utf-8")
        client = Groq(api_key=settings.groq_api_key, timeout=30.0, max_retries=0)
        resp = client.chat.completions.create(
            model=settings.groq_vision_model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "Describe ONLY clearly visible clothing attributes (garment type, visible color, pattern, collar/sleeve style) "
                                "for a fashion catalog. Do NOT guess exact fabric blend, retail/wholesale price, purchase cost, sizes, or stock quantity. "
                                f"Owner notes: {owner_notes}"
                            ),
                        },
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                }
            ],
            max_tokens=220,
        )
        return {
            "vision_used": True,
            "image_url": image_url,
            "visible_attributes": resp.choices[0].message.content,
        }
    except Exception as exc:
        return {
            "vision_used": False,
            "image_url": image_url,
            "note": f"Vision inspection unavailable ({exc}); relying on owner description and uploaded image.",
        }


def _dispatch_tool(
    db: Session,
    tool_name: str,
    args: Dict[str, Any],
    conversation_id: Optional[int],
    instruction: str,
) -> Dict[str, Any]:
    if tool_name == "search_inventory":
        items = search_inventory(
            db,
            _clean_str(args.get("query")),
            _clean_str(args.get("size")),
            _clean_str(args.get("color")),
            _clean_str(args.get("status")),
            _clean_str(args.get("category")),
        )
        return {"count": len(items), "items": items[:40]}

    if tool_name == "check_stock":
        return check_stock(
            db,
            _clean_str(args.get("product_query")),
            _clean_str(args.get("size")),
            _clean_str(args.get("color")),
            _clean_int(args.get("required_qty")),
        )

    if tool_name == "prepare_stock_update":
        updates = args.get("updates") or []
        if not updates:
            return {"error": "No stock updates provided.", "recoverable": True}
        before_rows = []
        preview_rows = []
        affected = []
        clean_updates = []
        for u in updates:
            vid = _clean_int(u.get("variant_id"))
            v = db.query(ProductVariant).options(joinedload(ProductVariant.product)).filter(ProductVariant.id == vid).first()
            if not v:
                return {"error": f"Variant ID {vid} not found.", "recoverable": True}
            qty = _clean_int(u.get("quantity"), 0)
            mode = _clean_str(u.get("mode"), "add")
            new_q = v.stock_qty + qty if mode == "add" else (v.stock_qty - qty if mode == "remove" else qty)
            if new_q < 0:
                return {"error": f"Insufficient stock for {v.product.name} ({v.size}, {v.color}): current stock is {v.stock_qty}, cannot remove {qty}."}
            clean_updates.append({
                "variant_id": v.id,
                "mode": mode,
                "quantity": qty,
                "reason": _clean_str(u.get("reason"), "Owner-approved AI stock update"),
                "new_low_threshold": _clean_int(u.get("new_low_threshold")),
                "new_target_qty": _clean_int(u.get("new_target_qty")),
            })
            before_rows.append({"sku": v.sku, "product": v.product.name, "size": v.size, "color": v.color, "stock_qty": v.stock_qty})
            preview_rows.append({
                "sku": v.sku,
                "product": v.product.name,
                "variant": f"{v.size} / {v.color}",
                "current_stock": v.stock_qty,
                "change": f"+{qty}" if mode == "add" else (f"-{qty}" if mode == "remove" else f"set {qty}"),
                "updated_stock": new_q,
            })
            affected.append(f"{v.sku}: {v.stock_qty} -> {new_q}")
        return create_pending_action(
            db,
            conversation_id,
            "STOCK_UPDATE",
            "INVENTORY",
            "Confirm Inventory Stock Update",
            _clean_str(args.get("summary"), "Update inventory stock levels"),
            {"updates": clean_updates},
            {"type": "stock_update", "rows": preview_rows, "before_state": before_rows, "affected_records": affected},
            instruction=instruction,
        )

    if tool_name == "get_low_stock":
        items = get_low_stock(db, _clean_str(args.get("category_filter")))
        return {"count": len(items), "items": items}

    if tool_name == "get_unsold_stock":
        return get_unsold_stock(db, _clean_int(args.get("days")))

    if tool_name == "generate_restock_report":
        return generate_restock_report(db, _clean_str(args.get("product_filter")))

    if tool_name == "search_products":
        prods = search_products(db, _clean_str(args.get("query")), _clean_str(args.get("category")), _clean_str(args.get("collection")))
        return {"count": len(prods), "products": prods[:30]}

    if tool_name == "analyze_product_image":
        return _analyze_image_with_groq(args["image_url"], _clean_str(args.get("owner_notes"), ""))

    if tool_name == "prepare_product_creation":
        variants_in = args.get("variants") or []
        norm_variants = [
            {
                "size": _clean_str(v.get("size"), "Standard"),
                "color": _clean_str(v.get("color"), "Standard"),
                "stock_qty": _clean_int(v.get("stock_qty"), 0),
            }
            for v in variants_in
        ]
        payload = {
            **args,
            "collection": _clean_str(args.get("collection")),
            "description": _clean_str(args.get("description")),
            "purchase_cost": _clean_float(args.get("purchase_cost"), 0.0),
            "min_wholesale_qty": _clean_int(args.get("min_wholesale_qty"), 10),
            "image_url": _clean_str(args.get("image_url")),
            "variants": norm_variants,
        }
        total_units = sum(v["stock_qty"] for v in norm_variants)
        preview = {
            "type": "create_product",
            "product_name": payload["name"],
            "category": payload["category"],
            "collection": payload["collection"],
            "retail_price": payload["retail_price"],
            "wholesale_price": payload["wholesale_price"],
            "purchase_cost": payload["purchase_cost"],
            "total_units": total_units,
            "image_url": payload["image_url"],
            "variants": norm_variants,
            "affected_records": [f"New Product: {payload['name']} ({len(norm_variants)} variants, {total_units} units)"],
        }
        return create_pending_action(
            db,
            conversation_id,
            "CREATE_PRODUCT",
            "PRODUCT",
            f"Confirm New Product: {payload['name']}",
            f"Create {payload['name']} in {payload['category']} with {len(norm_variants)} variant(s) totaling {total_units} units.",
            payload,
            preview,
            instruction=instruction,
        )

    if tool_name == "prepare_collection_creation":
        products_in = args.get("products") or []
        norm_products = []
        for p in products_in:
            p_variants = [
                {
                    "size": _clean_str(v.get("size"), "Standard"),
                    "color": _clean_str(v.get("color"), "Standard"),
                    "stock_qty": _clean_int(v.get("stock_qty"), 0),
                }
                for v in (p.get("variants") or [])
            ]
            norm_products.append({
                **p,
                "purchase_cost": _clean_float(p.get("purchase_cost"), 0.0),
                "image_url": _clean_str(p.get("image_url")),
                "variants": p_variants,
            })
        payload = {
            "collection_name": args["collection_name"],
            "season": _clean_str(args.get("season")),
            "description": _clean_str(args.get("description")),
            "products": norm_products,
        }
        total_products = len(norm_products)
        preview = {
            "type": "create_collection",
            "collection_name": payload["collection_name"],
            "season": payload["season"],
            "product_count": total_products,
            "products": [p["name"] for p in norm_products],
            "affected_records": [f"Collection {payload['collection_name']} ({total_products} products)"],
        }
        return create_pending_action(
            db,
            conversation_id,
            "CREATE_COLLECTION",
            "PRODUCT",
            f"Confirm Collection: {payload['collection_name']}",
            f"Create collection '{payload['collection_name']}' with {total_products} product(s).",
            payload,
            preview,
            instruction=instruction,
        )

    if tool_name == "prepare_product_update":
        pid = _clean_int(args.get("product_id"))
        prod = db.query(Product).filter(Product.id == pid).first()
        if not prod:
            return {"error": f"Product ID {pid} not found.", "recoverable": True}
        clean_payload = {k: v for k, v in args.items() if v is not None}
        preview = {
            "type": "update_product",
            "product_name": prod.name,
            "proposed_changes": {k: v for k, v in clean_payload.items() if k != "product_id"},
            "affected_records": [f"Update {prod.name}"],
        }
        return create_pending_action(
            db,
            conversation_id,
            "UPDATE_PRODUCT",
            "PRODUCT",
            f"Confirm Product Update: {prod.name}",
            f"Update fields on {prod.name}.",
            clean_payload,
            preview,
            instruction=instruction,
        )

    if tool_name == "prepare_bulk_price_update":
        prods = db.query(Product).filter(Product.id.in_(args["product_ids"])).all()
        if not prods:
            return {"error": "No matching products found.", "recoverable": True}
        r_pct = _clean_float(args.get("retail_percent"))
        r_delta = _clean_float(args.get("retail_delta"))
        w_pct = _clean_float(args.get("wholesale_percent"))
        w_delta = _clean_float(args.get("wholesale_delta"))
        rows = []
        for p in prods:
            new_ret = p.retail_price
            if r_pct is not None:
                new_ret = round(p.retail_price * (1 + r_pct / 100.0), 2)
            elif r_delta is not None:
                new_ret = max(1.0, round(p.retail_price + r_delta, 2))
            new_wh = p.wholesale_price
            if w_pct is not None:
                new_wh = round(p.wholesale_price * (1 + w_pct / 100.0), 2)
            elif w_delta is not None:
                new_wh = max(1.0, round(p.wholesale_price + w_delta, 2))
            rows.append({
                "product": p.name,
                "current_retail": p.retail_price,
                "proposed_retail": new_ret,
                "current_wholesale": p.wholesale_price,
                "proposed_wholesale": new_wh,
            })
        clean_args = {k: v for k, v in args.items() if v is not None}
        return create_pending_action(
            db,
            conversation_id,
            "UPDATE_PRODUCT_PRICES",
            "PRODUCT",
            f"Confirm Bulk Price Update ({len(rows)} products)",
            _clean_str(args.get("reason")) or f"Update prices for {len(rows)} matching products.",
            clean_args,
            {"type": "bulk_price_update", "rows": rows, "affected_records": [r["product"] for r in rows]},
            instruction=instruction,
        )

    if tool_name == "find_customer":
        custs = find_customer(db, _clean_str(args.get("query")), _clean_str(args.get("customer_type")))
        return {"count": len(custs), "customers": custs}

    if tool_name == "prepare_customer_creation":
        clean_args = {k: v for k, v in args.items() if v is not None}
        return create_pending_action(
            db,
            conversation_id,
            "CREATE_CUSTOMER",
            "ORDER",
            f"Confirm New Internal Customer: {args['name']}",
            f"Add {args['name']} ({args['customer_type']}) to internal customer records.",
            clean_args,
            {"type": "create_customer", **clean_args, "affected_records": [f"Customer {args['name']}"]},
            instruction=instruction,
        )

    if tool_name == "calculate_order_price":
        return calculate_order_price(db, args["items"], _clean_str(args.get("mode")), _clean_float(args.get("custom_discount_percent")))

    if tool_name == "calculate_profit_margin":
        return calculate_profit_margin(
            db,
            _clean_int(args.get("product_id")),
            _clean_str(args.get("mode"), "retail"),
            _clean_int(args.get("quantity"), 1),
        )

    if tool_name == "prepare_order":
        cid = _clean_int(args.get("customer_id"))
        custs = find_customer(db)
        cust = next((c for c in custs if c["id"] == cid), None)
        if not cust:
            return {"error": f"Customer ID {cid} not found.", "recoverable": True}
        pricing = calculate_order_price(
            db,
            args["items"],
            mode=_clean_str(args.get("order_type")) or cust["customer_type"],
            custom_discount_percent=_clean_float(args.get("discount_percent")),
        )
        if not pricing["all_stock_sufficient"]:
            return {
                "status": "INSUFFICIENT_STOCK",
                "message": "Confirmed order prevented due to insufficient stock.",
                "pricing": pricing,
                "suggestions": [
                    "Create order for the available stock quantity",
                    "Prepare a restock purchase order for the shortage",
                    "Prepare a conditional quotation",
                ],
            }
        clean_args = {
            "customer_id": cid,
            "order_type": pricing["mode"],
            "paid_amount": _clean_float(args.get("paid_amount"), 0.0),
            "payment_method": _clean_str(args.get("payment_method"), "Cash / UPI"),
            "discount_percent": _clean_float(args.get("discount_percent")),
            "notes": _clean_str(args.get("notes")),
            "items": args["items"],
        }
        preview = {
            "type": "create_order",
            "customer_name": cust["name"],
            "business_name": cust.get("business_name"),
            "order_type": pricing["mode"],
            "items": pricing["items"],
            "subtotal": pricing["subtotal"],
            "discount_percent": pricing["discount_percent"],
            "discount_amount": pricing["discount_amount"],
            "final_amount": pricing["final_amount"],
            "warnings": pricing["moq_warnings"],
            "affected_records": [f"New {pricing['mode'].title()} Order for {cust['name']} (Rs. {pricing['final_amount']:,.2f})"],
        }
        return create_pending_action(
            db,
            conversation_id,
            "CREATE_ORDER",
            "ORDER",
            f"Confirm Order & Invoice for {cust['name']}",
            f"Create {pricing['mode']} order totaling Rs. {pricing['final_amount']:,.2f}, deduct stock, and generate invoice PDF.",
            clean_args,
            preview,
            instruction=instruction,
        )

    if tool_name == "get_pending_orders":
        orders = get_pending_orders(db)
        cq = _clean_str(args.get("customer_query"))
        if cq:
            cq_low = cq.lower()
            orders = [o for o in orders if o["customer_name"] and cq_low in o["customer_name"].lower()]
        return {"count": len(orders), "orders": orders}

    if tool_name == "prepare_order_status_update":
        ord_num = _clean_str(args.get("order_number"), "").upper()
        order = db.query(Order).filter(Order.order_number == ord_num).first()
        if not order:
            return {"error": f"Order {ord_num} not found.", "recoverable": True}
        new_st = args["new_status"]
        is_cancel = new_st == "Cancelled"
        action_type = "CANCEL_ORDER" if is_cancel else "UPDATE_ORDER_STATUS"
        clean_args = {"order_number": ord_num, "new_status": new_st, "reason": _clean_str(args.get("reason"))}
        return create_pending_action(
            db,
            conversation_id,
            action_type,
            "ORDER",
            f"Confirm {'Order Cancellation' if is_cancel else 'Order Status Update'}: {order.order_number}",
            f"Change {order.order_number} status from {order.status} to {new_st}" + (" and restore stock." if is_cancel else "."),
            clean_args,
            {
                "type": "order_status",
                "order_number": order.order_number,
                "current_status": order.status,
                "new_status": new_st,
                "affected_records": [f"Order {order.order_number}: {order.status} -> {new_st}"],
            },
            instruction=instruction,
        )

    if tool_name == "prepare_quotation":
        cid = _clean_int(args.get("customer_id"))
        custs = find_customer(db)
        cust = next((c for c in custs if c["id"] == cid), None)
        if not cust:
            return {"error": f"Customer ID {cid} not found.", "recoverable": True}
        pricing = calculate_order_price(
            db,
            args["items"],
            mode=_clean_str(args.get("order_type")) or cust["customer_type"] or "wholesale",
            custom_discount_percent=_clean_float(args.get("discount_percent")),
        )
        clean_args = {
            "customer_id": cid,
            "order_type": pricing["mode"],
            "discount_percent": _clean_float(args.get("discount_percent")),
            "notes": _clean_str(args.get("notes")),
            "items": args["items"],
        }
        preview = {
            "type": "generate_quotation",
            "customer_name": cust.get("business_name") or cust["name"],
            "order_type": pricing["mode"],
            "items": pricing["items"],
            "subtotal": pricing["subtotal"],
            "discount_percent": pricing["discount_percent"],
            "discount_amount": pricing["discount_amount"],
            "final_amount": pricing["final_amount"],
            "stock_warnings": pricing["stock_warnings"],
            "moq_warnings": pricing["moq_warnings"],
            "note": "Inventory will NOT be deducted when generating a quotation.",
            "affected_records": [f"Quotation for {cust.get('business_name') or cust['name']} (Rs. {pricing['final_amount']:,.2f})"],
        }
        return create_pending_action(
            db,
            conversation_id,
            "GENERATE_QUOTATION",
            "BILLING",
            f"Confirm Quotation for {cust.get('business_name') or cust['name']}",
            f"Generate {pricing['mode']} quotation for Rs. {pricing['final_amount']:,.2f}" + (f" (Warning: {' '.join(pricing['stock_warnings'])})" if pricing["stock_warnings"] else ""),
            clean_args,
            preview,
            instruction=instruction,
        )

    if tool_name == "prepare_convert_quotation_to_order":
        q_num = _clean_str(args.get("quotation_number"), "").upper()
        qt = db.query(Quotation).options(joinedload(Quotation.items), joinedload(Quotation.customer)).filter(
            Quotation.quotation_number == q_num
        ).first()
        if not qt:
            return {"error": f"Quotation {q_num} not found.", "recoverable": True}
        if qt.status == "Converted":
            return {"error": f"Quotation {qt.quotation_number} is already converted."}
        pricing = calculate_order_price(
            db,
            [{"variant_id": it.variant_id, "quantity": it.quantity} for it in qt.items],
            mode=qt.order_type,
            custom_discount_percent=qt.discount_percent,
        )
        if not pricing["all_stock_sufficient"]:
            return {
                "status": "INSUFFICIENT_STOCK",
                "message": "Cannot convert quotation to confirmed order due to insufficient stock.",
                "pricing": pricing,
            }
        return create_pending_action(
            db,
            conversation_id,
            "CONVERT_QUOTATION_TO_ORDER",
            "ORDER",
            f"Confirm Converting {qt.quotation_number} to Order",
            f"Convert {qt.quotation_number} for {qt.customer.business_name or qt.customer.name} (Rs. {qt.total_amount:,.2f}) into a confirmed order + invoice.",
            {"quotation_number": qt.quotation_number},
            {
                "type": "convert_quotation",
                "quotation_number": qt.quotation_number,
                "customer_name": qt.customer.business_name or qt.customer.name,
                "final_amount": qt.total_amount,
                "items": pricing["items"],
                "affected_records": [f"Convert {qt.quotation_number} -> Confirmed Order"],
            },
            instruction=instruction,
        )

    if tool_name == "generate_invoice":
        return execute_generate_invoice(db, _clean_str(args.get("order_number"), ""))

    if tool_name == "prepare_record_payment":
        ord_num = _clean_str(args.get("order_number"), "").upper()
        order = db.query(Order).options(joinedload(Order.customer)).filter(Order.order_number == ord_num).first()
        if not order:
            return {"error": f"Order {ord_num} not found.", "recoverable": True}
        amt = round(_clean_float(args.get("amount"), 0.0), 2)
        balance = round(order.total_amount - order.paid_amount, 2)
        if amt <= 0 or amt > balance + 0.01:
            return {"error": f"Invalid payment Rs. {amt:,.2f}. Outstanding balance on {order.order_number} is Rs. {balance:,.2f}."}
        new_balance = round(max(0.0, balance - amt), 2)
        clean_args = {
            "order_number": ord_num,
            "amount": amt,
            "payment_method": _clean_str(args.get("payment_method"), "Cash / UPI"),
            "reference_note": _clean_str(args.get("reference_note")),
        }
        return create_pending_action(
            db,
            conversation_id,
            "RECORD_PAYMENT",
            "BILLING",
            f"Confirm Payment for {order.order_number}",
            f"Record Rs. {amt:,.2f} from {order.customer.name} towards {order.order_number}. Remaining balance: Rs. {new_balance:,.2f}.",
            clean_args,
            {
                "type": "record_payment",
                "order_number": order.order_number,
                "customer_name": order.customer.name,
                "amount": amt,
                "previous_balance": balance,
                "remaining_balance": new_balance,
                "affected_records": [f"Payment Rs. {amt:,.2f} on {order.order_number}"],
            },
            instruction=instruction,
        )

    if tool_name == "get_pending_payments":
        pays = get_pending_payments(db)
        return {"count": len(pays), "payments": pays}

    if tool_name == "find_supplier":
        sups = find_supplier(db, _clean_str(args.get("query")))
        return {"count": len(sups), "suppliers": sups}

    if tool_name == "prepare_supplier_creation":
        clean_args = {
            "name": _clean_str(args.get("name")),
            "contact_person": _clean_str(args.get("contact_person")),
            "phone": _clean_str(args.get("phone")),
            "email": _clean_str(args.get("email")),
            "address": _clean_str(args.get("address")),
            "lead_time_days": _clean_int(args.get("lead_time_days"), 5),
        }
        return create_pending_action(
            db,
            conversation_id,
            "CREATE_SUPPLIER",
            "SUPPLIER",
            f"Confirm New Supplier: {clean_args['name']}",
            f"Add supplier {clean_args['name']} to RK Fashion World.",
            clean_args,
            {"type": "create_supplier", **clean_args, "affected_records": [f"Supplier {clean_args['name']}"]},
            instruction=instruction,
        )

    if tool_name == "compare_suppliers":
        return compare_suppliers(db, _clean_str(args.get("product_query"), ""), _clean_int(args.get("quantity"), 50))

    if tool_name == "prepare_restock_plan":
        return prepare_restock_plan_data(db, _clean_str(args.get("filter")))

    if tool_name == "prepare_purchase_order":
        sid = _clean_int(args.get("supplier_id"))
        sup = db.query(Supplier).filter(Supplier.id == sid).first()
        if not sup:
            return {"error": f"Supplier ID {sid} not found.", "recoverable": True}
        preview_items = []
        clean_items = []
        total_cost = 0.0
        for it in (args.get("items") or []):
            vid = _clean_int(it.get("variant_id"))
            v = db.query(ProductVariant).options(joinedload(ProductVariant.product)).filter(ProductVariant.id == vid).first()
            if not v:
                return {"error": f"Variant ID {vid} not found.", "recoverable": True}
            sp = db.query(SupplierProduct).filter(SupplierProduct.supplier_id == sup.id, SupplierProduct.product_id == v.product_id).first()
            cost = _clean_float(it.get("unit_cost")) or (sp.unit_cost if sp else v.product.purchase_cost)
            qty = _clean_int(it.get("quantity"), 0)
            line_total = round(cost * qty, 2)
            total_cost += line_total
            clean_items.append({"variant_id": v.id, "quantity": qty, "unit_cost": cost})
            preview_items.append({
                "sku": v.sku,
                "product_name": v.product.name,
                "size": v.size,
                "color": v.color,
                "quantity": qty,
                "unit_cost": cost,
                "line_total": line_total,
            })
        clean_args = {"supplier_id": sup.id, "notes": _clean_str(args.get("notes")), "items": clean_items}
        return create_pending_action(
            db,
            conversation_id,
            "CREATE_PURCHASE_ORDER",
            "SUPPLIER",
            f"Confirm Purchase Order to {sup.name}",
            f"Create purchase order totaling Rs. {total_cost:,.2f} ({len(preview_items)} item line(s)). Stock updates only after physical receipt.",
            clean_args,
            {
                "type": "create_purchase_order",
                "supplier_name": sup.name,
                "items": preview_items,
                "total_amount": round(total_cost, 2),
                "affected_records": [f"PO to {sup.name} (Rs. {total_cost:,.2f})"],
            },
            instruction=instruction,
        )

    if tool_name == "get_pending_purchase_orders":
        pos = get_pending_purchase_orders(db)
        return {"count": len(pos), "purchase_orders": pos}

    if tool_name == "prepare_stock_receipt":
        po_num = _clean_str(args.get("po_number"), "").upper()
        po = db.query(PurchaseOrder).options(joinedload(PurchaseOrder.items), joinedload(PurchaseOrder.supplier)).filter(
            PurchaseOrder.po_number == po_num
        ).first()
        if not po:
            return {"error": f"Purchase order {po_num} not found.", "recoverable": True}
        if po.status == "Received":
            return {"error": f"Purchase order {po.po_number} has already been fully received."}
        rows = [
            {
                "sku": it.sku,
                "product_name": it.product_name,
                "ordered_qty": it.ordered_qty,
                "already_received": it.received_qty,
                "receiving_now": max(0, it.ordered_qty - it.received_qty),
            }
            for it in po.items if it.ordered_qty > it.received_qty
        ]
        return create_pending_action(
            db,
            conversation_id,
            "RECORD_STOCK_RECEIPT",
            "SUPPLIER",
            f"Confirm Stock Receipt for {po.po_number}",
            f"Confirm physical receipt of {sum(r['receiving_now'] for r in rows)} units from {po.supplier.name} and update inventory.",
            {"po_number": po.po_number, "notes": _clean_str(args.get("notes"))},
            {
                "type": "stock_receipt",
                "po_number": po.po_number,
                "supplier_name": po.supplier.name,
                "rows": rows,
                "affected_records": [f"Receipt for {po.po_number}"],
            },
            instruction=instruction,
        )

    if tool_name == "check_return_eligibility":
        return check_return_eligibility(
            db,
            _clean_str(args.get("order_number"), ""),
            _clean_int(args.get("variant_id")),
            _clean_int(args.get("quantity"), 1),
        )

    if tool_name == "prepare_return":
        ord_num = _clean_str(args.get("order_number"), "").upper()
        vid = _clean_int(args.get("variant_id"))
        qty = _clean_int(args.get("quantity"), 1)
        reason = _clean_str(args.get("reason"), "Owner-approved product return")
        elig = check_return_eligibility(db, ord_num, vid, qty)
        if not elig["eligible"]:
            return {"error": elig["reason"], "eligibility": elig}
        refund = round(elig["unit_price"] * qty, 2)
        clean_args = {
            "order_number": ord_num,
            "variant_id": vid,
            "quantity": qty,
            "condition": args["condition"],
            "reason": reason,
        }
        return create_pending_action(
            db,
            conversation_id,
            "PROCESS_RETURN",
            "RETURN",
            f"Confirm Return for {elig['order_number']}",
            f"Return {qty} unit(s) ({args['condition']}) for {elig['customer_name']}. Refund recorded: Rs. {refund:,.2f}.",
            clean_args,
            {
                "type": "process_return",
                "order_number": elig["order_number"],
                "customer_name": elig["customer_name"],
                "quantity": qty,
                "condition": args["condition"],
                "refund_amount": refund,
                "reason": reason,
                "affected_records": [f"Return on {elig['order_number']} ({args['condition']})"],
            },
            instruction=instruction,
        )

    if tool_name == "prepare_exchange":
        ord_num = _clean_str(args.get("order_number"), "").upper()
        orig_id = _clean_int(args.get("original_variant_id"))
        repl_id = _clean_int(args.get("replacement_variant_id"))
        qty = _clean_int(args.get("quantity"), 1)
        reason = _clean_str(args.get("reason"), "Size/variant exchange")
        elig = check_return_eligibility(db, ord_num, orig_id, qty)
        if not elig["eligible"]:
            return {"error": elig["reason"], "eligibility": elig}
        orig_v = db.query(ProductVariant).options(joinedload(ProductVariant.product)).filter(ProductVariant.id == orig_id).first()
        repl_v = db.query(ProductVariant).options(joinedload(ProductVariant.product)).filter(ProductVariant.id == repl_id).first()
        if not repl_v:
            return {"error": "Replacement variant not found.", "recoverable": True}
        if repl_v.stock_qty < qty:
            return {"error": f"Insufficient replacement stock for {repl_v.product.name} ({repl_v.size}): {repl_v.stock_qty} available."}
        order = db.query(Order).filter(Order.order_number == elig["order_number"]).first()
        repl_price = repl_v.product.wholesale_price if order.order_type == "wholesale" else repl_v.product.retail_price
        price_diff = round((repl_price - elig["unit_price"]) * qty, 2)
        clean_args = {
            "order_number": ord_num,
            "original_variant_id": orig_id,
            "replacement_variant_id": repl_id,
            "quantity": qty,
            "returned_condition": args["returned_condition"],
            "reason": reason,
        }
        return create_pending_action(
            db,
            conversation_id,
            "PROCESS_EXCHANGE",
            "RETURN",
            f"Confirm Exchange for {elig['order_number']}",
            f"Exchange {qty}x {orig_v.product.name} ({orig_v.size}) [{args['returned_condition']}] with {repl_v.product.name} ({repl_v.size}). Price difference: Rs. {price_diff:,.2f}.",
            clean_args,
            {
                "type": "process_exchange",
                "order_number": elig["order_number"],
                "customer_name": elig["customer_name"],
                "original_variant": f"{orig_v.product.name} ({orig_v.size}, {orig_v.color})",
                "replacement_variant": f"{repl_v.product.name} ({repl_v.size}, {repl_v.color})",
                "replacement_available_stock": repl_v.stock_qty,
                "returned_condition": args["returned_condition"],
                "price_difference": price_diff,
                "affected_records": [f"Exchange on {elig['order_number']}: {orig_v.size} -> {repl_v.size}"],
            },
            instruction=instruction,
        )

    if tool_name == "get_sales_summary":
        return get_sales_summary(db, _clean_str(args.get("period"), "today"))

    if tool_name == "generate_business_report":
        return generate_business_report(db, _clean_str(args.get("report_type"), "DAILY"), generated_by="OWNER_COMMAND")

    if tool_name == "analyze_unsold_inventory":
        return analyze_unsold_inventory(db, _clean_int(args.get("days")))

    if tool_name == "get_business_alerts":
        return {"alerts": get_business_alerts(db)}

    if tool_name == "generate_recommendations":
        return {"recommendations": generate_recommendations(db)}

    if tool_name == "prepare_update_business_settings":
        settings = db.query(BusinessSettings).first()
        changes = {k: v for k, v in args.items() if v is not None}
        if not changes:
            return {"error": "No settings changes provided.", "recoverable": True}
        before = {k: getattr(settings, k, None) for k in changes}
        return create_pending_action(
            db,
            conversation_id,
            "UPDATE_SETTINGS",
            "SETTINGS",
            "Confirm Business Rule Update",
            "Update RK Fashion World operational rules in Business Settings.",
            changes,
            {"type": "update_settings", "before_state": before, "proposed": changes, "affected_records": list(changes.keys())},
            instruction=instruction,
        )

    if tool_name == "confirm_pending_action":
        return confirm_pending_action(db, args["action_token"])

    if tool_name == "cancel_pending_action":
        return cancel_pending_action(db, args["action_token"])

    if tool_name == "get_latest_pending_action":
        if not conversation_id:
            return {"pending_action": None}
        return {"pending_action": get_latest_pending_action(db, conversation_id)}

    return {"error": f"Unknown tool: {tool_name}", "recoverable": True}


def execute_tool(
    db: Session,
    tool_name: str,
    args: Optional[Dict[str, Any]],
    conversation_id: Optional[int],
    instruction: str,
) -> Dict[str, Any]:
    """Dispatch a tool call safely with validation error recovery instead of crashing."""
    safe_args = args if isinstance(args, dict) else {}
    try:
        return _dispatch_tool(db, tool_name, safe_args, conversation_id, instruction)
    except (ValueError, TypeError, KeyError) as exc:
        return {
            "error": str(exc),
            "recoverable": True,
            "hint": f"Verify parameters for {tool_name} or ask the owner for missing essential details.",
        }
