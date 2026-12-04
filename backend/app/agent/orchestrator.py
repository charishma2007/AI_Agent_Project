"""Central AI Agent Orchestrator using Groq native tool calling, token optimization, and rate-limit resilience."""

from datetime import datetime, timezone
import json
from typing import Any, Callable, Dict, List, Optional, Set
import uuid
from sqlalchemy.orm import Session

from app.agent.action_executor import get_latest_pending_action
from app.agent.rate_limiter import (
    GroqRateLimitExceeded,
    call_groq_with_rate_limit_handling,
    compact_tool_result,
    select_relevant_tools,
)
from app.agent.tools import AGENT_TOOLS, execute_tool
from app.config import get_settings
from app.models import (
    AIConversation,
    AIMessage,
    AITaskHistory,
    BusinessSettings,
    PendingAction,
)
from app.services.order_billing_service import _next_sequence


MAX_AGENT_STEPS = 6
MAX_HISTORY_MESSAGES = 6


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


STAGE_LABELS = {
    "search_inventory": "Checking current stock and inventory records",
    "check_stock": "Checking current stock availability",
    "get_low_stock": "Scanning low-stock and out-of-stock variants",
    "get_unsold_stock": "Checking unsold inventory aging",
    "generate_restock_report": "Calculating replenishment quantities",
    "prepare_stock_update": "Preparing stock update confirmation",
    "search_products": "Retrieving product catalog information",
    "analyze_product_image": "Inspecting uploaded product image",
    "prepare_product_creation": "Preparing new product summary for approval",
    "prepare_collection_creation": "Preparing collection creation summary",
    "prepare_product_update": "Preparing product update summary",
    "prepare_bulk_price_update": "Validating bulk price changes",
    "find_customer": "Retrieving internal customer records",
    "prepare_customer_creation": "Preparing customer record for approval",
    "calculate_order_price": "Calculating prices, discounts, and stock checks",
    "calculate_profit_margin": "Computing profit margin",
    "prepare_order": "Validating stock and preparing order summary",
    "get_pending_orders": "Retrieving pending orders",
    "prepare_order_status_update": "Preparing order status change",
    "prepare_quotation": "Validating stock and preparing quotation",
    "prepare_convert_quotation_to_order": "Revalidating stock to convert quotation",
    "generate_invoice": "Generating PDF invoice",
    "prepare_record_payment": "Validating payment against balance due",
    "get_pending_payments": "Retrieving outstanding customer payments",
    "find_supplier": "Retrieving supplier records",
    "prepare_supplier_creation": "Preparing supplier record for approval",
    "compare_suppliers": "Comparing supplier prices and lead times",
    "prepare_restock_plan": "Preparing consolidated restock plan",
    "prepare_purchase_order": "Preparing purchase order for approval",
    "get_pending_purchase_orders": "Retrieving pending purchase orders",
    "prepare_stock_receipt": "Validating purchase order receipt quantities",
    "check_return_eligibility": "Checking return and exchange policy eligibility",
    "prepare_return": "Preparing return summary for approval",
    "prepare_exchange": "Validating replacement stock and exchange summary",
    "get_sales_summary": "Computing real-time sales and financial summary",
    "generate_business_report": "Generating business report PDF and CSV",
    "analyze_unsold_inventory": "Analyzing slow-moving and unsold inventory",
    "get_business_alerts": "Retrieving active business alerts",
    "generate_recommendations": "Generating actionable business recommendations",
    "prepare_update_business_settings": "Preparing business rule update",
    "confirm_pending_action": "Executing approved database operation & verifying records",
    "cancel_pending_action": "Cancelling pending action",
    "get_latest_pending_action": "Checking active pending approval",
}


def _build_system_prompt(
    db: Session,
    conversation_id: int,
    attachments: List[Dict[str, Any]],
    selected_groups: Set[str],
    pending: Optional[Dict[str, Any]],
) -> str:
    settings = db.query(BusinessSettings).first()
    mode = settings.mode if settings else "retail"
    lang = settings.language if settings else "en"

    parts = [
        'You are the Central AI Business Agent for RK Fashion World ("You Command. AI Executes."), serving the Business Owner only.',
        f"Mode: {mode.upper()} | Currency: INR (₹) | UI Language: {lang}.",
        "Multilingual Rule: Understand English, Telugu (తెలుగు), Hindi (हिंदी), mixed Telugu-English (Tenglish), and mixed Hindi-English (Hinglish). "
        "Reply in the SAME language/style as the owner's current message (Telugu->Telugu, Hindi->Hindi, English->English, Tenglish->Tenglish/Telugu, Hinglish->Hinglish/Hindi), unless the owner asks for a specific language. "
        "Keep product names, SKUs, customer/supplier names, order IDs, and ₹ amounts exact—never translate identifiers.",
    ]

    if "billing" in selected_groups or "order" in selected_groups or "settings" in selected_groups:
        t1_q = settings.wholesale_tier1_qty if settings else 25
        t1_d = settings.wholesale_tier1_discount if settings else 5
        t2_q = settings.wholesale_tier2_qty if settings else 75
        t2_d = settings.wholesale_tier2_discount if settings else 10
        parts.append(f"Wholesale tiers: {t1_d}% >= {t1_q} units, {t2_d}% >= {t2_q} units.")
        from app.models import Quotation
        latest_quote = db.query(Quotation).order_by(Quotation.created_at.desc()).first()
        if latest_quote:
            parts.append(f"Latest quotation: {latest_quote.quotation_number} ({latest_quote.status}, Rs.{latest_quote.total_amount:,.2f}).")

    if "return" in selected_groups:
        parts.append(f"Return/Exchange window: {settings.return_window_days if settings else 14} days.")

    if pending:
        parts.append(
            f"Active PendingAction: token={pending['action_token']}, type={pending['action_type']}, summary={pending['summary']}"
        )

    if attachments:
        parts.append(
            "Attachments: " + ", ".join(f"{a.get('filename')} ({a.get('url')})" for a in attachments)
        )

    parts.append(
        "Scope: Only help with RK Fashion World business operations and data, including products/catalog, inventory, customers/orders, "
        "billing/payments, suppliers/purchase orders, returns/exchanges, reports/alerts/recommendations, and business settings. "
        "For anything outside this scope—including general knowledge, entertainment, public figures/actors, politics, or unrelated tasks—"
        "do not answer the question or use tools to investigate it. Briefly explain that you can help only with RK Fashion World operations "
        "and invite the owner to ask an in-scope question.\n"
        "Rules:\n"
        "1. Use tools to read real DB records; never invent SKUs, stock, prices, or IDs. No manual forms exist.\n"
        "2. Omit or pass null for unspecified optional filters; if size/color/qty omitted on stock lookups, show all matching variants.\n"
        "3. Never guess price, cost, sizes, or stock from images; ask only for missing essential info before calling prepare_*.\n"
        "4. All DB-changing actions must go through prepare_* (one confirmation card). On natural-language confirmation ('Yes, proceed', 'Confirm'), call confirm_pending_action.\n"
        "5. On INSUFFICIENT_STOCK, report requested vs available vs shortage and offer alternatives. Keep replies concise.\n"
        "6. Present multi-record results as concise headings, bullets, or Markdown tables; the owner interface renders these as structured views.\n"
        "7. Never output raw JSON, internal tool payloads, or code fences as a business answer. Summarize only the real records returned by tools.\n"
        "8. Include clear prices, quantities, and status wording when relevant. For products, identify the name/SKU and distinguish retail from wholesale pricing."
    )
    return "\n".join(parts)


def _friendly_error_message(exc: Exception) -> str:
    if isinstance(exc, GroqRateLimitExceeded):
        return str(exc)
    raw = str(exc)
    low = raw.lower()
    if "401" in low or "invalid_api_key" in low or "authentication" in low:
        return "AI Agent authentication failed. Please check that a valid GROQ_API_KEY is configured in your .env file."
    if "429" in low or "rate_limit" in low or "rate limit" in low:
        return "Your request could not be completed because the AI service is temporarily rate-limited. No unconfirmed business changes were made."
    if "timeout" in low or "connection" in low or "connect" in low:
        return "Could not reach the Groq AI service right now. Please check your internet connection and try again."
    if "model_not_found" in low:
        return "The configured Groq model is unavailable for this API key. Please check GROQ_MODEL in .env."
    if "tool_use_failed" in low or "did not match schema" in low:
        return "I had trouble matching the exact details for that command. Could you rephrase or specify the product, size, quantity, or customer?"
    return "The AI Agent encountered a temporary service issue and could not complete that request. No database records were changed."


def _categorize_tools(tool_names: List[str]) -> str:
    joined = " ".join(tool_names)
    if "stock" in joined or "unsold" in joined or "restock_report" in joined:
        return "INVENTORY"
    if "product" in joined or "collection" in joined:
        return "PRODUCT"
    if "order" in joined or "customer" in joined:
        return "ORDER"
    if "quotation" in joined or "invoice" in joined or "payment" in joined or "price" in joined or "margin" in joined:
        return "BILLING"
    if "supplier" in joined or "purchase_order" in joined or "restock_plan" in joined:
        return "SUPPLIER"
    if "return" in joined or "exchange" in joined:
        return "RETURN"
    if "settings" in joined:
        return "SETTINGS"
    return "REPORT"


def _extract_structured_cards(tool_results: List[Dict[str, Any]]) -> Dict[str, Any]:
    pending_actions: List[Dict[str, Any]] = []
    documents: List[Dict[str, Any]] = []
    tables: List[Dict[str, Any]] = []
    verifications: List[Dict[str, Any]] = []
    product_cards: Dict[str, Dict[str, Any]] = {}
    summary_cards: Dict[str, Dict[str, Any]] = {}
    alert_cards: Dict[str, Dict[str, Any]] = {}
    recommendation_cards: Dict[str, Dict[str, Any]] = {}

    def add_table(title: str, rows: Any, limit: int = 12) -> None:
        if isinstance(rows, list) and rows and all(isinstance(row, dict) for row in rows):
            tables.append({"title": title, "rows": rows[:limit], "total_rows": len(rows)})

    def add_summary(label: str, value: Any, value_format: str = "number") -> None:
        if value is not None:
            summary_cards[label] = {"label": label, "value": value, "format": value_format}

    for tr in tool_results:
        name = tr["tool"]
        res = tr["result"]
        if not isinstance(res, dict):
            continue
        if res.get("status") == "AWAITING_APPROVAL" and res.get("action_token"):
            pending_actions.append(res)
        if res.get("status") == "COMPLETED" and res.get("action_token"):
            verifications.append(res)
            inner = res.get("result", {})
            for key in ("invoice", "quotation", "purchase_order"):
                if isinstance(inner.get(key), dict) and inner[key].get("pdf_url"):
                    documents.append({"label": f"Download {key.replace('_', ' ').title()} PDF", "url": inner[key]["pdf_url"], "type": "pdf"})
            if inner.get("pdf_url"):
                documents.append({"label": "Download Receipt PDF", "url": inner["pdf_url"], "type": "pdf"})
        if name == "generate_invoice" and isinstance(res.get("invoice"), dict) and res["invoice"].get("pdf_url"):
            documents.append({"label": f"Invoice {res['invoice']['invoice_number']} PDF", "url": res["invoice"]["pdf_url"], "type": "pdf"})
        if name == "generate_business_report":
            if res.get("pdf_url"):
                documents.append({"label": f"Report {res.get('report_number', '')} PDF", "url": res["pdf_url"], "type": "pdf"})
            if res.get("csv_url"):
                documents.append({"label": f"Report {res.get('report_number', '')} CSV", "url": res["csv_url"], "type": "csv"})
        if name == "search_products":
            products = res.get("products") or []
            for product in products:
                if not isinstance(product, dict) or not product.get("sku_prefix"):
                    continue
                variants = product.get("variants") or []
                product_cards[product["sku_prefix"]] = {
                    "name": product.get("name"),
                    "sku_prefix": product["sku_prefix"],
                    "category": product.get("category"),
                    "collection": product.get("collection"),
                    "description": (product.get("description") or "")[:160],
                    "image_url": product.get("image_url"),
                    "retail_price": product.get("retail_price"),
                    "wholesale_price": product.get("wholesale_price"),
                    "total_stock": product.get("total_stock"),
                    "variant_count": len(variants),
                    "variants": [
                        {
                            "sku": variant.get("sku"),
                            "size": variant.get("size"),
                            "color": variant.get("color"),
                            "stock_qty": variant.get("stock_qty"),
                        }
                        for variant in variants[:5]
                    ],
                }
            add_summary("Products found", res.get("count", len(products)))
        if name in {"search_inventory", "get_low_stock"}:
            rows = res.get("items") or []
            title = "Inventory by variant" if name == "search_inventory" else "Low-stock variants"
            add_table(title, rows)
            if name == "search_inventory":
                add_summary("Variants found", res.get("count", len(rows)))
                add_summary("Available units", sum(row.get("stock_qty", 0) for row in rows if isinstance(row, dict)))
            else:
                add_summary("Low-stock variants", res.get("count", len(rows)))
        if name == "check_stock":
            add_summary("Available units", res.get("total_available_qty"))
            add_summary("Requested units", res.get("requested_qty"))
            sufficient = res.get("sufficient", res.get("combined_sufficient", res.get("any_variant_sufficient")))
            if sufficient is not None:
                add_summary("Stock check", "Sufficient" if sufficient else "Shortage", "status")
            add_table("Stock by variant", res.get("matches"))
        if name == "calculate_order_price":
            add_summary("Quoted total", res.get("final_amount"), "currency")
            add_summary("Estimated cost", res.get("estimated_cost"), "currency")
            add_summary("Estimated profit", res.get("estimated_profit"), "currency")
            if res.get("profit_margin_percent") is not None:
                add_summary("Profit margin", f"{res['profit_margin_percent']}%", "text")
            add_table("Order price breakdown", res.get("items"))
        if name == "calculate_profit_margin":
            add_summary("Selling price", res.get("effective_unit_price"), "currency")
            add_summary("Purchase cost", res.get("purchase_cost"), "currency")
            add_summary("Profit per unit", res.get("profit_per_unit"), "currency")
            if res.get("margin_percent") is not None:
                add_summary("Profit margin", f"{res['margin_percent']}%", "text")
        if name == "get_sales_summary":
            period = str(res.get("period", "today")).lower()
            period_label = {"today": "Today's", "weekly": "Weekly", "monthly": "Monthly"}.get(period, period.title())
            add_summary(f"{period_label} sales", res.get("period_sales"), "currency")
            add_summary("Orders", res.get("period_orders_count"))
            add_summary("Estimated profit", res.get("estimated_profit"), "currency")
            add_summary("Outstanding payments", res.get("outstanding_payments"), "currency")
            add_summary("Available units", res.get("total_available_stock"))
            add_summary("Low-stock variants", res.get("low_stock_count"))
            add_table("Best-selling products", res.get("best_sellers"), limit=5)
        if name == "generate_business_report" and isinstance(res.get("summary"), dict):
            report_summary = res["summary"]
            add_summary("Report sales", report_summary.get("period_sales"), "currency")
            add_summary("Orders", report_summary.get("period_orders_count"))
            add_summary("Estimated profit", report_summary.get("estimated_profit"), "currency")
            add_summary("Outstanding payments", report_summary.get("outstanding_payments"), "currency")
            add_table("Best-selling products", report_summary.get("best_sellers"), limit=5)
        if name in {"get_unsold_stock", "analyze_unsold_inventory"}:
            unsold_rows = res.get("items") or []
            add_summary("Unsold variants", res.get("count"))
            add_table("Unsold inventory", unsold_rows)
        if name == "get_business_alerts":
            for alert in res.get("alerts") or []:
                if isinstance(alert, dict):
                    key = str(alert.get("alert_key") or alert.get("title") or len(alert_cards))
                    alert_cards[key] = alert
        if name == "generate_recommendations":
            for recommendation in res.get("recommendations") or []:
                if isinstance(recommendation, dict):
                    key = str(recommendation.get("title") or len(recommendation_cards))
                    recommendation_cards[key] = recommendation
        if name == "compare_suppliers" and res.get("offers"):
            add_table(f"Supplier Comparison - {res.get('product_name', '')}", res["offers"])
        if name == "prepare_restock_plan" and res.get("items"):
            add_table("Recommended Restock Plan", res["items"])

        list_keys = {
            "find_customer": ("customers", "Customer records"),
            "find_supplier": ("suppliers", "Supplier records"),
            "get_pending_orders": ("orders", "Pending orders"),
            "get_pending_payments": ("payments", "Outstanding payments"),
            "get_pending_purchase_orders": ("purchase_orders", "Pending purchase orders"),
            "generate_restock_report": ("items", "Restock recommendations"),
        }
        if name in list_keys:
            result_key, title = list_keys[name]
            add_table(title, res.get(result_key))

    return {
        "pending_actions": pending_actions,
        "documents": documents,
        "tables": tables,
        "verifications": verifications,
        "product_cards": list(product_cards.values())[:6],
        "product_count": max(
            (tr["result"].get("count", 0) for tr in tool_results
             if tr.get("tool") == "search_products" and isinstance(tr.get("result"), dict)),
            default=0,
        ),
        "summary_cards": list(summary_cards.values()),
        "alerts": list(alert_cards.values())[:6],
        "recommendations": list(recommendation_cards.values())[:6],
    }


def _compact_history_messages(recent_msgs: List[AIMessage]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    total = len(recent_msgs)
    for idx, m in enumerate(recent_msgs):
        content_text = m.content or ""
        is_recent_turn = idx >= total - 2
        if not is_recent_turn and len(content_text) > 420:
            content_text = content_text[:400] + "..."
        if m.role == "user" and m.attachments_json and is_recent_turn:
            try:
                atts = json.loads(m.attachments_json)
                if atts:
                    content_text += "\n[Attachments: " + ", ".join(f"{a.get('filename')} ({a.get('url')})" for a in atts) + "]"
            except Exception:
                pass
        out.append({"role": m.role, "content": content_text})
    return out


def run_agent_turn(
    db: Session,
    conversation: AIConversation,
    user_message: str,
    attachments: Optional[List[Dict[str, Any]]] = None,
    emit_stage: Optional[Callable[[str, str], None]] = None,
    groq_client_override: Any = None,
) -> Dict[str, Any]:
    """
    Execute one complete conversational turn through Groq tool calling
    with dynamic tool pruning, compact context, concurrency guard, and RPM/TPM retry handling.
    """
    settings = get_settings()
    attachments = attachments or []
    request_id = uuid.uuid4().hex[:10]

    def stage(label: str, state: str = "completed"):
        if emit_stage:
            emit_stage(label, state)

    stage("Understanding instruction", "in_progress")

    api_key = (settings.groq_api_key or "").strip()
    if not groq_client_override and (not api_key or api_key == "your_api_key_here"):
        err_msg = (
            "AI Agent unavailable: GROQ_API_KEY is not configured. "
            "Add a valid GROQ_API_KEY in your .env file and restart the backend."
        )
        task_code = _next_sequence(db, AITaskHistory, AITaskHistory.task_code, "TSK-", 1001)
        db.add(AITaskHistory(
            task_code=task_code,
            conversation_id=conversation.id,
            instruction=user_message,
            category="SYSTEM",
            approval_status="NOT_REQUIRED",
            execution_status="Failed",
            result_summary=err_msg,
            is_automatic=False,
            completed_at=_now(),
        ))
        db.commit()
        return {
            "ok": False,
            "error": err_msg,
            "preserved_command": user_message,
            "request_id": request_id,
            "conversation_id": conversation.id,
            "stages": [{"label": "Understanding instruction", "status": "failed"}],
        }

    # Save user message
    user_msg_row = AIMessage(
        conversation_id=conversation.id,
        role="user",
        content=user_message,
        attachments_json=json.dumps(attachments) if attachments else None,
    )
    db.add(user_msg_row)
    if conversation.title == "Command Session" and len(user_message.strip()) > 2:
        conversation.title = user_message.strip()[:70]
    conversation.updated_at = _now()
    db.flush()

    recent_msgs = (
        db.query(AIMessage)
        .filter(AIMessage.conversation_id == conversation.id)
        .order_by(AIMessage.created_at.asc())
        .all()
    )[-MAX_HISTORY_MESSAGES:]

    pending = get_latest_pending_action(db, conversation.id)
    recent_ctx_text = " ".join(m.content[:180] for m in recent_msgs[:-1] if m.content)
    selected_tools, selected_groups = select_relevant_tools(
        AGENT_TOOLS,
        user_message,
        recent_context=recent_ctx_text,
        pending_action=pending,
        has_attachments=bool(attachments),
    )

    llm_messages: List[Dict[str, Any]] = [
        {"role": "system", "content": _build_system_prompt(db, conversation.id, attachments, selected_groups, pending)}
    ]
    llm_messages.extend(_compact_history_messages(recent_msgs))

    stages_trace: List[Dict[str, str]] = [{"label": "Understanding instruction", "status": "completed"}]
    tool_trace: List[Dict[str, Any]] = []
    executed_tool_names: List[str] = []
    in_turn_read_cache: Dict[str, Dict[str, Any]] = {}

    try:
        if groq_client_override is not None:
            client = groq_client_override
        else:
            from groq import Groq
            client = Groq(api_key=api_key, timeout=45.0, max_retries=0)

        active_model = settings.groq_model
        final_reply = ""

        for _step in range(MAX_AGENT_STEPS):
            def _retry_cb(msg: str):
                stage(msg, "in_progress")
                stages_trace.append({"label": msg, "status": "completed"})

            response, active_model = call_groq_with_rate_limit_handling(
                client,
                model=active_model,
                messages=llm_messages,
                tools=selected_tools,
                max_tokens=650,
                temperature=0.1,
                max_retries=3,
                max_total_wait=30.0,
                on_retry_stage=_retry_cb,
            )

            choice = response.choices[0].message
            tool_calls = getattr(choice, "tool_calls", None) or []

            if not tool_calls:
                final_reply = choice.content or "Task processed."
                break

            llm_messages.append({
                "role": "assistant",
                "content": choice.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in tool_calls
                ],
            })

            for tc in tool_calls:
                t_name = tc.function.name
                executed_tool_names.append(t_name)
                stage_label = STAGE_LABELS.get(t_name, f"Executing {t_name}")
                stage(stage_label, "in_progress")
                stages_trace.append({"label": stage_label, "status": "completed"})

                try:
                    t_args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError as je:
                    result = {
                        "error": f"Invalid JSON arguments for {t_name}: {je}",
                        "recoverable": True,
                        "hint": "Retry with valid JSON object arguments.",
                    }
                    tool_trace.append({"tool": t_name, "args": {}, "result": result})
                    llm_messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result),
                    })
                    continue

                is_write_tool = t_name.startswith("prepare_") or t_name in {"confirm_pending_action", "cancel_pending_action", "generate_invoice", "generate_business_report"}
                cache_key = f"{t_name}:{json.dumps(t_args, sort_keys=True)}"

                if not is_write_tool and cache_key in in_turn_read_cache:
                    result = in_turn_read_cache[cache_key]
                else:
                    if t_name.startswith("prepare_") and t_name != "prepare_restock_plan":
                        prev_pa = (
                            db.query(PendingAction)
                            .filter(
                                PendingAction.conversation_id == conversation.id,
                                PendingAction.status == "AWAITING_APPROVAL",
                            )
                            .all()
                        )
                        for old in prev_pa:
                            old.status = "CANCELLED"
                            old.resolved_at = _now()

                    result = execute_tool(db, t_name, t_args, conversation.id, user_message)
                    if not is_write_tool:
                        in_turn_read_cache[cache_key] = result

                tool_trace.append({"tool": t_name, "args": t_args, "result": result})
                compact_res = compact_tool_result(t_name, result)
                llm_messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(compact_res, default=str),
                })

        if not final_reply:
            final_reply = "Executed requested tools. Please review the results above."

    except Exception as exc:
        db.rollback()
        raw_err = f"[{request_id}] Groq API error: {exc}"
        friendly_err = _friendly_error_message(exc)
        is_rl = isinstance(exc, GroqRateLimitExceeded) or "429" in str(exc) or "rate_limit" in str(exc).lower()
        task_code = _next_sequence(db, AITaskHistory, AITaskHistory.task_code, "TSK-", 1001)
        db.add(AITaskHistory(
            task_code=task_code,
            conversation_id=conversation.id,
            instruction=user_message,
            category=_categorize_tools(executed_tool_names) if executed_tool_names else "SYSTEM",
            tools_executed_json=json.dumps(executed_tool_names) if executed_tool_names else None,
            approval_status="NOT_REQUIRED",
            execution_status="Failed",
            result_summary=raw_err[:500],
            is_automatic=False,
            completed_at=_now(),
        ))
        db.commit()
        return {
            "ok": False,
            "error": friendly_err,
            "rate_limited": is_rl,
            "limit_type": exc.limit_type if isinstance(exc, GroqRateLimitExceeded) else None,
            "wait_seconds": exc.wait_seconds if isinstance(exc, GroqRateLimitExceeded) else None,
            "preserved_command": user_message,
            "request_id": request_id,
            "conversation_id": conversation.id,
            "stages": stages_trace + [{"label": "Rate Limit Reached" if is_rl else "Execution Interrupted", "status": "failed"}],
        }

    cards = _extract_structured_cards(tool_trace)
    final_stage = "Awaiting owner approval" if cards["pending_actions"] else "Task completed"
    stage(final_stage, "completed")
    stages_trace.append({"label": final_stage, "status": "completed"})

    if executed_tool_names and not cards["pending_actions"] and not any(t["tool"] in {"confirm_pending_action", "cancel_pending_action"} for t in tool_trace):
        task_code = _next_sequence(db, AITaskHistory, AITaskHistory.task_code, "TSK-", 1001)
        db.add(AITaskHistory(
            task_code=task_code,
            conversation_id=conversation.id,
            instruction=user_message,
            category=_categorize_tools(executed_tool_names),
            tools_executed_json=json.dumps(executed_tool_names),
            affected_records_json=json.dumps([f"{len(executed_tool_names)} tool(s) executed"]),
            approval_status="NOT_REQUIRED",
            execution_status="Completed",
            result_summary=final_reply[:300],
            is_automatic=False,
            created_at=_now(),
            completed_at=_now(),
        ))

    assistant_msg = AIMessage(
        conversation_id=conversation.id,
        role="assistant",
        content=final_reply,
        tool_calls_json=json.dumps(tool_trace, default=str) if tool_trace else None,
        execution_stages_json=json.dumps(stages_trace),
        structured_cards_json=json.dumps(cards, default=str),
    )
    db.add(assistant_msg)
    conversation.updated_at = _now()
    db.commit()
    db.refresh(assistant_msg)

    return {
        "ok": True,
        "request_id": request_id,
        "model_used": active_model,
        "tools_sent_count": len(selected_tools),
        "conversation_id": conversation.id,
        "message_id": assistant_msg.id,
        "reply": final_reply,
        "stages": stages_trace,
        "tool_calls": tool_trace,
        "cards": cards,
        "mutated_database": bool(cards["verifications"]) or any(t["tool"] == "generate_business_report" for t in tool_trace),
    }
