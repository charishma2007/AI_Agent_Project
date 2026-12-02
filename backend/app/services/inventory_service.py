"""Inventory & Stock domain services with deterministic calculations and strict validation."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.models import (
    BusinessSettings,
    InventoryTransaction,
    Notification,
    Product,
    ProductVariant,
)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _variant_to_dict(v: ProductVariant) -> Dict[str, Any]:
    product = v.product
    primary_img = next((img.image_url for img in product.images if img.is_primary), None)
    if not primary_img and product.images:
        primary_img = product.images[0].image_url
    status = "Out of Stock" if v.stock_qty == 0 else ("Low Stock" if v.stock_qty <= v.low_stock_threshold else "In Stock")
    return {
        "variant_id": v.id,
        "product_id": product.id,
        "product_name": product.name,
        "category": product.category.name if product.category else None,
        "collection": product.collection.name if product.collection else None,
        "image_url": primary_img,
        "sku": v.sku,
        "size": v.size,
        "color": v.color,
        "stock_qty": v.stock_qty,
        "damaged_qty": v.damaged_qty,
        "low_stock_threshold": v.low_stock_threshold,
        "target_stock_qty": v.target_stock_qty,
        "status": status,
        "retail_price": product.retail_price,
        "wholesale_price": product.wholesale_price,
        "purchase_cost": product.purchase_cost,
        "last_sold_at": v.last_sold_at.isoformat() if v.last_sold_at else None,
        "updated_at": v.updated_at.isoformat() if v.updated_at else None,
    }


_FILLER_TOKENS = {"all", "available", "stock", "check", "pieces", "pcs", "units", "unit", "the", "for", "of", "show", "me", "please"}


def normalize_search_tokens(query: Optional[str]) -> List[str]:
    """Tokenize product/inventory query and normalize common clothing plurals safely."""
    if not query:
        return []
    import re
    raw_tokens = [re.sub(r"[^\w\-']", "", t).strip() for t in query.split()]
    tokens: List[str] = []
    for tok in raw_tokens:
        if not tok:
            continue
        low = tok.lower()
        if low in _FILLER_TOKENS:
            continue
        if low in {"tshirts", "t-shirts"}:
            tokens.append("t-shirt")
        elif low == "tshirt":
            tokens.append("t-shirt")
        elif low.endswith("ies") and len(low) > 4:
            tokens.append(low[:-3] + "y")
        elif low.endswith("es") and len(low) > 4 and low.endswith(("sses", "xes", "ches", "shes")):
            tokens.append(low[:-2])
        elif low.endswith("s") and len(low) > 3 and low not in {"jeans", "pants", "socks", "chinos", "loafers", "sneakers", "shorts", "kids"}:
            tokens.append(low[:-1])
        else:
            tokens.append(low)
    return tokens


def search_inventory(
    db: Session,
    query: Optional[str] = None,
    size: Optional[str] = None,
    color: Optional[str] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
) -> List[Dict[str, Any]]:
    q = (
        db.query(ProductVariant)
        .join(Product)
        .options(
            joinedload(ProductVariant.product).joinedload(Product.category),
            joinedload(ProductVariant.product).joinedload(Product.collection),
            joinedload(ProductVariant.product).joinedload(Product.images),
        )
        .filter(Product.is_active == True)
    )
    tokens = normalize_search_tokens(query)
    for tok in tokens:
        like = f"%{tok}%"
        q = q.filter(
            or_(
                Product.name.ilike(like),
                ProductVariant.sku.ilike(like),
                ProductVariant.color.ilike(like),
                ProductVariant.size.ilike(like),
                Product.sku_prefix.ilike(like),
            )
        )
    if size and str(size).strip():
        q = q.filter(ProductVariant.size.ilike(str(size).strip()))
    if color and str(color).strip():
        q = q.filter(ProductVariant.color.ilike(f"%{str(color).strip()}%"))
    results = [_variant_to_dict(v) for v in q.order_by(Product.name, ProductVariant.size).all()]
    if status and str(status).strip():
        s_norm = str(status).strip().lower()
        results = [r for r in results if r["status"].lower() == s_norm]
    if category and str(category).strip():
        c_norm = str(category).strip().lower()
        results = [r for r in results if r["category"] and c_norm in r["category"].lower()]
    return results


def check_stock(
    db: Session,
    product_query: Optional[str] = None,
    size: Optional[str] = None,
    color: Optional[str] = None,
    required_qty: Optional[int] = None,
) -> Dict[str, Any]:
    matches = search_inventory(db, query=product_query, size=size, color=color)
    if not matches and (size or color):
        # Fallback: search by product name alone, then match size/color in Python
        all_for_prod = search_inventory(db, query=product_query)
        filtered = all_for_prod
        if size and str(size).strip():
            filtered = [m for m in filtered if m["size"].lower() == str(size).strip().lower()]
        if color and str(color).strip():
            filtered = [m for m in filtered if str(color).strip().lower() in m["color"].lower()]
        matches = filtered or all_for_prod

    total_available = sum(m["stock_qty"] for m in matches)
    if required_qty is not None:
        req = int(required_qty)
        annotated = []
        for m in matches:
            shortage = max(0, req - m["stock_qty"])
            annotated.append({
                **m,
                "requested_qty": req,
                "shortage": shortage,
                "sufficient": m["stock_qty"] >= req,
            })
        if len(annotated) == 1:
            avail = annotated[0]["stock_qty"]
            return {
                "matches": annotated,
                "count": 1,
                "requested_qty": req,
                "available_qty": avail,
                "total_available_qty": avail,
                "shortage": max(0, req - avail),
                "sufficient": avail >= req,
            }
        return {
            "matches": annotated,
            "count": len(annotated),
            "requested_qty": req,
            "total_available_qty": total_available,
            "any_variant_sufficient": any(m["sufficient"] for m in annotated),
            "combined_sufficient": total_available >= req,
        }
    return {
        "matches": matches,
        "count": len(matches),
        "total_available_qty": total_available,
    }


def get_low_stock(db: Session, category_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    variants = (
        db.query(ProductVariant)
        .join(Product)
        .options(
            joinedload(ProductVariant.product).joinedload(Product.category),
            joinedload(ProductVariant.product).joinedload(Product.images),
        )
        .filter(Product.is_active == True, ProductVariant.stock_qty <= ProductVariant.low_stock_threshold)
        .order_by(ProductVariant.stock_qty.asc())
        .all()
    )
    items = []
    cf = category_filter.strip().lower() if category_filter else None
    cf_singular = cf[:-1] if cf and cf.endswith("s") and len(cf) > 3 else cf
    for v in variants:
        if cf:
            cat_name = v.product.category.name.lower() if v.product.category else ""
            prod_name = v.product.name.lower()
            if cf not in cat_name and cf not in prod_name and (not cf_singular or (cf_singular not in cat_name and cf_singular not in prod_name)):
                continue
        d = _variant_to_dict(v)
        d["recommended_restock_qty"] = max(0, v.target_stock_qty - v.stock_qty)
        items.append(d)
    return items


def get_unsold_stock(db: Session, days: Optional[int] = None) -> Dict[str, Any]:
    settings = db.query(BusinessSettings).first()
    threshold_days = days if days is not None else (settings.unsold_days_threshold if settings else 90)
    cutoff = _now() - timedelta(days=threshold_days)

    variants = (
        db.query(ProductVariant)
        .join(Product)
        .options(
            joinedload(ProductVariant.product).joinedload(Product.category),
            joinedload(ProductVariant.product).joinedload(Product.images),
        )
        .filter(
            Product.is_active == True,
            ProductVariant.stock_qty > 0,
            or_(ProductVariant.last_sold_at == None, ProductVariant.last_sold_at < cutoff),
        )
        .all()
    )
    now = _now()
    items = []
    for v in variants:
        age_days = (now - v.last_sold_at).days if v.last_sold_at else 120
        d = _variant_to_dict(v)
        d["stock_age_days"] = age_days
        d["stock_value_at_cost"] = round(v.stock_qty * v.product.purchase_cost, 2)
        d["suggested_clearance_discount_pct"] = 20 if age_days >= 110 else 15
        d["suggested_clearance_price"] = round(v.product.retail_price * (0.80 if age_days >= 110 else 0.85), 2)
        items.append(d)
    return {
        "threshold_days": threshold_days,
        "count": len(items),
        "items": sorted(items, key=lambda x: x["stock_age_days"], reverse=True),
    }


def generate_restock_report(db: Session, product_filter: Optional[str] = None) -> Dict[str, Any]:
    low_items = get_low_stock(db)
    if product_filter:
        pf = product_filter.lower()
        low_items = [
            item for item in low_items
            if pf in item["product_name"].lower() or (item["category"] and pf in item["category"].lower())
        ]
    total_units = sum(i["recommended_restock_qty"] for i in low_items)
    est_cost = sum(i["recommended_restock_qty"] * i["purchase_cost"] for i in low_items)
    return {
        "low_stock_count": len(low_items),
        "total_recommended_units": total_units,
        "estimated_purchase_cost": round(est_cost, 2),
        "items": low_items,
    }


def execute_stock_update(
    db: Session,
    updates: List[Dict[str, Any]],
    reference_type: str = "AI_UPDATE",
    reference_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute validated stock updates atomically.
    Each item in updates: {variant_id, mode: 'add'|'remove'|'set', quantity, reason, new_low_threshold?, new_target_qty?}
    """
    before_state = []
    after_state = []
    affected = []

    for upd in updates:
        variant = (
            db.query(ProductVariant)
            .options(joinedload(ProductVariant.product))
            .filter(ProductVariant.id == upd["variant_id"])
            .first()
        )
        if not variant:
            raise ValueError(f"Variant ID {upd['variant_id']} not found.")

        prev_qty = variant.stock_qty
        mode = upd.get("mode", "add")
        qty = int(upd["quantity"])
        if qty < 0:
            raise ValueError("Stock update quantity cannot be negative.")

        if mode == "add":
            new_qty = prev_qty + qty
            change_qty = qty
        elif mode == "remove":
            new_qty = prev_qty - qty
            change_qty = -qty
        elif mode == "set":
            new_qty = qty
            change_qty = qty - prev_qty
        else:
            raise ValueError(f"Unsupported stock update mode: {mode}")

        if new_qty < 0:
            raise ValueError(
                f"Insufficient stock for {variant.product.name} ({variant.size}, {variant.color}): "
                f"available {prev_qty}, cannot remove {qty}."
            )

        before_state.append({
            "variant_id": variant.id,
            "sku": variant.sku,
            "product": variant.product.name,
            "size": variant.size,
            "color": variant.color,
            "stock_qty": prev_qty,
            "low_stock_threshold": variant.low_stock_threshold,
        })

        variant.stock_qty = new_qty
        if upd.get("new_low_threshold") is not None:
            variant.low_stock_threshold = int(upd["new_low_threshold"])
        if upd.get("new_target_qty") is not None:
            variant.target_stock_qty = int(upd["new_target_qty"])
        variant.updated_at = _now()

        db.add(
            InventoryTransaction(
                variant_id=variant.id,
                change_qty=change_qty,
                previous_qty=prev_qty,
                new_qty=new_qty,
                reason=upd.get("reason") or "Owner-approved AI stock update",
                reference_type=reference_type,
                reference_id=reference_id or variant.sku,
                notes=upd.get("notes"),
            )
        )

        # Auto-resolve low/out-of-stock notification if stock is now healthy
        if new_qty > variant.low_stock_threshold:
            alert_keys = [f"low_stock:{variant.id}", f"out_of_stock:{variant.id}"]
            db.query(Notification).filter(Notification.alert_key.in_(alert_keys)).update(
                {"is_resolved": True, "updated_at": _now()},
                synchronize_session=False,
            )

        after_state.append({
            "variant_id": variant.id,
            "sku": variant.sku,
            "product": variant.product.name,
            "size": variant.size,
            "color": variant.color,
            "stock_qty": new_qty,
            "status": "Out of Stock" if new_qty == 0 else ("Low Stock" if new_qty <= variant.low_stock_threshold else "In Stock"),
        })
        affected.append(f"{variant.sku} ({prev_qty} -> {new_qty})")

    db.flush()
    return {
        "updated_count": len(after_state),
        "before_state": before_state,
        "after_state": after_state,
        "affected_records": affected,
    }
