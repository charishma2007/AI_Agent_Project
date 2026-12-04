"""Groq API rate-limit handling (RPM/TPM detection, headers, backoff, concurrency) and token optimization."""

import random
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple


_GROQ_CONCURRENCY_LOCK = threading.Lock()
_LAST_RATE_STATE: Dict[str, Any] = {
    "next_allowed_at": 0.0,
    "remaining_requests": None,
    "remaining_tokens": None,
}


class GroqRateLimitExceeded(Exception):
    """Raised when Groq rate limits cannot be recovered within policy."""

    def __init__(self, limit_type: str, wait_seconds: float, message: str):
        super().__init__(message)
        self.limit_type = limit_type  # "RPM" | "TPM" | "RATE_LIMIT"
        self.wait_seconds = wait_seconds
        self.raw_message = message


def parse_duration_seconds(value: Optional[str]) -> Optional[float]:
    """Parse Retry-After or Groq x-ratelimit-reset-* strings (e.g. '2.5', '1m30s', '500ms')."""
    if value is None:
        return None
    s = str(value).strip().lower()
    if not s:
        return None
    try:
        return max(0.0, float(s))
    except ValueError:
        pass

    total = 0.0
    matched = False
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(ms|s|m|h)", s):
        matched = True
        val = float(num)
        if unit == "ms":
            total += val / 1000.0
        elif unit == "s":
            total += val
        elif unit == "m":
            total += val * 60.0
        elif unit == "h":
            total += val * 3600.0
    return total if matched else None


def _extract_headers(exc: Exception) -> Dict[str, str]:
    resp = getattr(exc, "response", None)
    if resp is None:
        return {}
    headers = getattr(resp, "headers", None)
    if not headers:
        return {}
    return {str(k).lower(): str(v) for k, v in headers.items()}


def detect_rate_limit_type(exc: Exception, headers: Dict[str, str]) -> str:
    """Detect whether a 429 is TPD (tokens/day), TPM (tokens/min), or RPM (requests/min)."""
    msg = str(exc).lower()
    if "tokens per day" in msg or "tpd" in msg:
        return "TPD"
    if "tokens per minute" in msg or "tpm" in msg or "request too large" in msg or ("tokens" in msg and "limit" in msg):
        return "TPM"
    if "requests per minute" in msg or "rpm" in msg or ("requests" in msg and "limit" in msg):
        return "RPM"
    if headers.get("x-ratelimit-remaining-tokens") == "0":
        return "TPM"
    if headers.get("x-ratelimit-remaining-requests") == "0":
        return "RPM"
    return "RATE_LIMIT"


def _format_wait_human(seconds: Optional[float]) -> str:
    if not seconds or seconds <= 0:
        return ""
    secs = int(round(seconds))
    if secs >= 60:
        mins, rem = divmod(secs, 60)
        return f" (~{mins}m {rem}s)" if rem else f" (~{mins}m)"
    return f" (~{secs}s)"


def is_rate_limit_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code == 429:
        return True
    resp = getattr(exc, "response", None)
    if resp is not None and getattr(resp, "status_code", None) == 429:
        return True
    low = str(exc).lower()
    return "429" in low or "rate_limit" in low or "rate limit" in low or "too many requests" in low


def compute_wait_seconds(
    exc: Exception,
    headers: Dict[str, str],
    attempt: int,
    limit_type: str,
    base_delay: float = 1.5,
    max_single_wait: float = 20.0,
) -> float:
    """Compute wait duration using Groq reset headers + exponential backoff with jitter."""
    header_waits: List[float] = []
    retry_after = parse_duration_seconds(headers.get("retry-after"))
    if retry_after is not None:
        header_waits.append(retry_after)

    if limit_type == "TPM":
        reset_tok = parse_duration_seconds(headers.get("x-ratelimit-reset-tokens"))
        if reset_tok is not None:
            header_waits.append(reset_tok)
    elif limit_type == "RPM":
        reset_req = parse_duration_seconds(headers.get("x-ratelimit-reset-requests"))
        if reset_req is not None:
            header_waits.append(reset_req)
    else:
        for h_key in ("x-ratelimit-reset-tokens", "x-ratelimit-reset-requests"):
            val = parse_duration_seconds(headers.get(h_key))
            if val is not None:
                header_waits.append(val)

    exp_backoff = base_delay * (2 ** attempt)
    jitter = random.uniform(0.15, 0.55)
    target = max(header_waits) if header_waits else exp_backoff
    target = max(target, exp_backoff if not header_waits else target) + jitter
    return min(max_single_wait, max(0.5, target))


def friendly_rate_limit_message(limit_type: str, wait_seconds: Optional[float] = None, after_retries: bool = False) -> str:
    wait_hint = _format_wait_human(wait_seconds)
    if limit_type == "TPD":
        return (
            f"The AI daily token usage limit has been reached{wait_hint}. "
            "Please wait for the token limit to reset before continuing. No unconfirmed business changes were made."
        )
    if after_retries:
        if limit_type == "TPM":
            return (
                "The AI token usage limit has been reached. Please wait for the token limit to reset before continuing. "
                "No unconfirmed business changes were made."
            )
        return (
            "Your request could not be completed because the AI service is still rate-limited. "
            "No unconfirmed business changes were made."
        )
    if limit_type == "TPM":
        return f"The AI token usage limit has been reached{wait_hint}. Please wait for the token limit to reset before continuing."
    return f"AI service is temporarily busy. Your request has been safely paused. Please retry after the indicated wait time{wait_hint}."


def _update_pacing_from_headers(headers: Dict[str, str]) -> None:
    if not headers:
        return
    rem_req = headers.get("x-ratelimit-remaining-requests")
    rem_tok = headers.get("x-ratelimit-remaining-tokens")
    _LAST_RATE_STATE["remaining_requests"] = int(rem_req) if rem_req and rem_req.isdigit() else None
    _LAST_RATE_STATE["remaining_tokens"] = int(rem_tok) if rem_tok and rem_tok.isdigit() else None

    now = time.monotonic()
    if _LAST_RATE_STATE["remaining_requests"] == 0:
        wait = parse_duration_seconds(headers.get("x-ratelimit-reset-requests")) or 1.5
        _LAST_RATE_STATE["next_allowed_at"] = max(_LAST_RATE_STATE["next_allowed_at"], now + min(wait, 5.0))
    elif _LAST_RATE_STATE["remaining_tokens"] is not None and _LAST_RATE_STATE["remaining_tokens"] < 1200:
        wait = parse_duration_seconds(headers.get("x-ratelimit-reset-tokens")) or 1.5
        _LAST_RATE_STATE["next_allowed_at"] = max(_LAST_RATE_STATE["next_allowed_at"], now + min(wait, 5.0))


def call_groq_with_rate_limit_handling(
    client: Any,
    *,
    model: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    max_tokens: int = 800,
    temperature: float = 0.1,
    max_retries: int = 3,
    max_total_wait: float = 30.0,
    on_retry_stage: Optional[Callable[[str], None]] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> Tuple[Any, str]:
    """
    Execute a Groq chat completion with concurrency lock, header pacing,
    RPM/TPM detection, Retry-After/reset compliance, and bounded exponential backoff.
    Returns (parsed_response, model_used).
    """
    active_model = model
    preferred_fallbacks = [
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    ]
    total_waited = 0.0
    tool_schema_retries = 0
    attempt = 0

    with _GROQ_CONCURRENCY_LOCK:
        # Proactive brief pacing if previous response exhausted remaining quota
        now = time.monotonic()
        if _LAST_RATE_STATE["next_allowed_at"] > now:
            pace = min(5.0, _LAST_RATE_STATE["next_allowed_at"] - now)
            if pace > 0:
                sleep_fn(pace)

        while True:
            try:
                completions = client.chat.completions
                raw_api = getattr(completions, "with_raw_response", None)
                if raw_api is not None:
                    raw_resp = raw_api.create(
                        model=active_model,
                        messages=messages,
                        tools=tools if tools else None,
                        tool_choice="auto" if tools else None,
                        temperature=temperature,
                        max_tokens=max_tokens,
                    )
                    headers = {str(k).lower(): str(v) for k, v in getattr(raw_resp, "headers", {}).items()}
                    _update_pacing_from_headers(headers)
                    return raw_resp.parse(), active_model

                resp = completions.create(
                    model=active_model,
                    messages=messages,
                    tools=tools if tools else None,
                    tool_choice="auto" if tools else None,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                return resp, active_model

            except Exception as exc:
                err_low = str(exc).lower()
                headers = _extract_headers(exc)

                if is_rate_limit_error(exc):
                    limit_type = detect_rate_limit_type(exc, headers)
                    should_retry = headers.get("x-should-retry", "").lower() != "false"
                    header_wait = parse_duration_seconds(headers.get("retry-after"))

                    if limit_type == "TPD" or not should_retry:
                        raise GroqRateLimitExceeded(
                            limit_type,
                            header_wait or 0.0,
                            friendly_rate_limit_message(limit_type, wait_seconds=header_wait, after_retries=False),
                        ) from exc

                    if attempt >= max_retries:
                        raise GroqRateLimitExceeded(
                            limit_type,
                            header_wait or 0.0,
                            friendly_rate_limit_message(limit_type, wait_seconds=header_wait, after_retries=True),
                        ) from exc

                    wait_sec = compute_wait_seconds(exc, headers, attempt, limit_type)
                    if total_waited + wait_sec > max_total_wait:
                        raise GroqRateLimitExceeded(
                            limit_type,
                            wait_sec,
                            friendly_rate_limit_message(limit_type, wait_seconds=wait_sec, after_retries=False),
                        ) from exc

                    attempt += 1
                    total_waited += wait_sec
                    if on_retry_stage:
                        on_retry_stage(
                            f"Rate limit ({limit_type}) — waiting {wait_sec:.1f}s before retry {attempt}/{max_retries}"
                        )
                    sleep_fn(wait_sec)
                    continue

                if "model_not_found" in err_low and hasattr(client, "models"):
                    available_ids = {m.id for m in client.models.list().data}
                    next_model = next((m for m in preferred_fallbacks if m in available_ids and m != active_model), None)
                    if not next_model:
                        raise
                    active_model = next_model
                    continue

                if ("tool_use_failed" in err_low or "did not match schema" in err_low) and tool_schema_retries < 2:
                    tool_schema_retries += 1
                    messages.append({
                        "role": "system",
                        "content": (
                            "Previous tool call failed schema validation. Use valid required types and omit unused optional fields or pass null. "
                            "If essential info is missing from the owner, ask conversationally."
                        ),
                    })
                    continue

                raise


# --- Dynamic Tool Selection (Reduces TPM significantly per request) ---

MODULE_TOOL_GROUPS: Dict[str, List[str]] = {
    "inventory": [
        "search_inventory",
        "check_stock",
        "prepare_stock_update",
        "get_low_stock",
        "get_unsold_stock",
        "generate_restock_report",
    ],
    "product": [
        "search_products",
        "analyze_product_image",
        "prepare_product_creation",
        "prepare_collection_creation",
        "prepare_product_update",
        "prepare_bulk_price_update",
    ],
    "order": [
        "find_customer",
        "prepare_customer_creation",
        "calculate_order_price",
        "prepare_order",
        "get_pending_orders",
        "prepare_order_status_update",
        "search_inventory",
    ],
    "billing": [
        "find_customer",
        "calculate_order_price",
        "calculate_profit_margin",
        "prepare_quotation",
        "prepare_convert_quotation_to_order",
        "generate_invoice",
        "prepare_record_payment",
        "get_pending_payments",
        "search_inventory",
    ],
    "supplier": [
        "find_supplier",
        "prepare_supplier_creation",
        "compare_suppliers",
        "prepare_restock_plan",
        "prepare_purchase_order",
        "get_pending_purchase_orders",
        "prepare_stock_receipt",
        "get_low_stock",
        "search_inventory",
    ],
    "return": [
        "check_return_eligibility",
        "prepare_return",
        "prepare_exchange",
        "get_pending_orders",
        "search_inventory",
    ],
    "report": [
        "get_sales_summary",
        "generate_business_report",
        "analyze_unsold_inventory",
        "get_business_alerts",
        "generate_recommendations",
        "get_low_stock",
        "get_pending_payments",
        "get_pending_purchase_orders",
    ],
    "settings": [
        "prepare_update_business_settings",
    ],
}

MODULE_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "inventory": (
        "stock", "inventory", "available", "quantity", "qty", "units", "pieces", "pcs",
        "low-stock", "low stock", "out of stock", "unsold", "threshold",
        # Tenglish & Telugu
        "enni", "undhi", "undi", "unnayi", "unna", "add cheyyi", "chupinchu", "list cheyyi",
        "స్టాక్", "నిల్వ", "ఎన్ని", "ఉంది", "ఉన్నాయి", "తక్కువ",
        # Hinglish & Hindi
        "kitna", "kitne", "kitni", "hai", "batao", "dikhao", "bacha", "khatam",
        "स्टॉक", "कितना", "कितने", "कम", "उपलब्ध",
    ),
    "product": (
        "add product", "new product", "create product", "update product", "deactivate product",
        "collection", "catalog", "price", "prices", "image", "photo", "upload",
        "ధర", "ప్రొడక్ట్", "కలెక్షన్", "ఫోటో",
        "उत्पाद", "प्रोडक्ट", "कलेक्शन", "कीमत", "दाम", "फ़ोटो", "नया",
    ),
    "order": (
        "order", "ord-", "customer", "cancel", "pickup", "status", "convert",
        "ఆర్డర్", "కస్టమర్", "రద్దు",
        "ऑर्डर", "ग्राहक", "रद्द", "बनाओ",
    ),
    "billing": (
        "quotation", "quote", "qt-", "invoice", "inv-", "bill", "billing", "payment",
        "paid", "outstanding", "due", "discount", "margin", "profit", "wholesale",
        "కొటేషన్", "బిల్లు", "ఇన్వాయిస్", "చెల్లింపు", "బాకీ", "డబ్బులు",
        "कोटेशन", "बिल", "चालान", "भुगतान", "बकाया", "रसीद", "पैसे", "छूट",
    ),
    "supplier": (
        "supplier", "restock", "replenish", "purchase order", "po-", "po ", "received",
        "receipt", "delivery", "overdue", "compare",
        "సప్లయర్", "రీస్టాక్", "కొనుగోలు", "వచ్చింది", "పోల్చు",
        "सप्लायर", "रीस्टॉक", "खरीद", "आया", "तुलना",
    ),
    "return": (
        "return", "exchange", "damaged", "resellable", "refund", "replace",
        "రిటర్న్", "ఎక్స్ఛేంజ్", "మార్పు", "పాడైంది",
        "वापसी", "रिटर्न", "बदलो", "एक्सचेंज", "खराब", "रिफंड",
    ),
    "report": (
        "report", "summary", "analytics", "sales", "revenue", "alert", "insight",
        "recommend", "daily", "weekly", "monthly", "today", "unsold",
        "రిపోర్ట్", "నివేదిక", "అమ్మకాలు", "ఈరోజు", "హెచ్చరికలు",
        "रिपोर्ट", "बिक्री", "आज", "सारांश", "अलर्ट",
    ),
    "settings": (
        "setting", "rule", "threshold", "policy", "window", "moq", "mode",
        "సెట్టింగ్", "నియమం", "సెట్టింగ్స్", "नियम", "सेटिंग",
    ),
}

ACTION_CATEGORY_TO_GROUP: Dict[str, str] = {
    "INVENTORY": "inventory",
    "PRODUCT": "product",
    "ORDER": "order",
    "BILLING": "billing",
    "SUPPLIER": "supplier",
    "RETURN": "return",
    "SETTINGS": "settings",
    "REPORT": "report",
}


def detect_relevant_modules(
    text: str,
    recent_context: str = "",
    pending_category: Optional[str] = None,
    has_attachments: bool = False,
) -> Set[str]:
    combined = f"{text} {recent_context}".lower()
    groups: Set[str] = set()
    for group, kws in MODULE_KEYWORDS.items():
        if any(kw in combined for kw in kws):
            groups.add(group)

    if has_attachments:
        groups.add("product")
    if pending_category and pending_category.upper() in ACTION_CATEGORY_TO_GROUP:
        groups.add(ACTION_CATEGORY_TO_GROUP[pending_category.upper()])

    # Quotation <-> Order conversions share billing + order
    if "billing" in groups and ("convert" in combined or "order" in combined):
        groups.add("order")
    if "inventory" in groups and ("restock" in combined or "supplier" in combined or "po" in combined):
        groups.add("supplier")
    return groups


def select_relevant_tools(
    all_tools: List[Dict[str, Any]],
    user_message: str,
    recent_context: str = "",
    pending_action: Optional[Dict[str, Any]] = None,
    has_attachments: bool = False,
) -> Tuple[List[Dict[str, Any]], Set[str]]:
    """Select only the tool schemas needed for the current command to minimize TPM."""
    low = user_message.lower().strip()
    is_pure_confirm_or_cancel = bool(
        pending_action
        and any(w in low for w in ("yes", "proceed", "confirm", "cancel", "decline", "okay", "ok", "do it", "cheyyi", "అవును", "వద్దు", "సరే", "हाँ", "ठीक", "रद्द", "करो"))
        and len(low.split()) <= 8
    )

    if is_pure_confirm_or_cancel:
        allowed_names = {"confirm_pending_action", "cancel_pending_action", "get_latest_pending_action"}
        return [t for t in all_tools if t["function"]["name"] in allowed_names], {"approval"}

    groups = detect_relevant_modules(
        user_message,
        recent_context=recent_context,
        pending_category=pending_action.get("category") if pending_action else None,
        has_attachments=has_attachments,
    )

    # Specific intent tightening: if only restock planning/PO is asked, skip broad inventory write tools if not needed
    if "restock" in low and "update" not in low and "add " not in low:
        groups.discard("inventory")
        groups.add("supplier")

    # Fallback compact read+action set if ambiguous / non-Latin Telugu script without ASCII keywords
    if not groups:
        groups = {"inventory", "order", "billing", "supplier", "report"}

    allowed_names: Set[str] = set()
    for g in groups:
        allowed_names.update(MODULE_TOOL_GROUPS.get(g, ()))

    if pending_action:
        allowed_names.update({"confirm_pending_action", "cancel_pending_action", "get_latest_pending_action"})

    selected = []
    for t in all_tools:
        if t["function"]["name"] in allowed_names:
            # Compact description slightly at request time to save TPM without losing schema fidelity
            fn = dict(t["function"])
            fn["description"] = fn["description"].split(".")[0].strip() + "."
            selected.append({"type": "function", "function": fn})
    return selected, groups


def compact_tool_result(tool_name: str, result: Any) -> Any:
    """Trim redundant metadata and cap large arrays before passing tool results back to the LLM."""
    if not isinstance(result, dict):
        return result

    strip_keys = {"image_url", "images", "created_at", "updated_at", "last_sold_at", "description", "notes", "before_state"}

    def _trim_row(row: Any) -> Any:
        if not isinstance(row, dict):
            return row
        out = {}
        for k, v in row.items():
            if k in strip_keys:
                continue
            if k == "variants" and isinstance(v, list):
                out[k] = [{"id": x.get("id"), "sku": x.get("sku"), "size": x.get("size"), "color": x.get("color"), "stock_qty": x.get("stock_qty")} for x in v[:8]]
            elif k == "items" and isinstance(v, list):
                out[k] = [_trim_row(x) for x in v[:10]]
            else:
                out[k] = v
        return out

    compact: Dict[str, Any] = {}
    for k, v in result.items():
        if k in {"before_state"}:
            continue
        if isinstance(v, list) and len(v) > 15 and k in {"items", "products", "orders", "customers", "suppliers", "purchase_orders", "payments"}:
            compact[k] = [_trim_row(x) for x in v[:15]]
            compact[f"{k}_truncated"] = f"Showing 15 of {len(v)} records. Refine query to see others."
        elif isinstance(v, list):
            compact[k] = [_trim_row(x) for x in v]
        elif k == "preview" and isinstance(v, dict):
            compact[k] = {pk: pv for pk, pv in v.items() if pk not in {"before_state", "image_url"}}
        else:
            compact[k] = v
    return compact
