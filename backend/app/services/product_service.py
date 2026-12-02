"""Product & Collection domain services."""

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.image_assets import create_garment_svg
from app.config import get_settings
from app.models import (
    BusinessSettings,
    Category,
    Collection,
    InventoryTransaction,
    Product,
    ProductImage,
    ProductVariant,
)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def product_to_dict(p: Product) -> Dict[str, Any]:
    primary_img = next((img.image_url for img in p.images if img.is_primary), None)
    if not primary_img and p.images:
        primary_img = p.images[0].image_url
    total_stock = sum(v.stock_qty for v in p.variants)
    sizes = list(dict.fromkeys(v.size for v in p.variants))
    colors = list(dict.fromkeys(v.color for v in p.variants))
    return {
        "id": p.id,
        "sku_prefix": p.sku_prefix,
        "name": p.name,
        "description": p.description,
        "category": p.category.name if p.category else None,
        "category_id": p.category_id,
        "collection": p.collection.name if p.collection else None,
        "collection_id": p.collection_id,
        "retail_price": p.retail_price,
        "wholesale_price": p.wholesale_price,
        "purchase_cost": p.purchase_cost,
        "min_wholesale_qty": p.min_wholesale_qty,
        "total_stock": total_stock,
        "sizes": sizes,
        "colors": colors,
        "image_url": primary_img,
        "images": [{"id": i.id, "image_url": i.image_url, "is_primary": i.is_primary} for i in p.images],
        "variants": [
            {
                "id": v.id,
                "sku": v.sku,
                "size": v.size,
                "color": v.color,
                "stock_qty": v.stock_qty,
                "damaged_qty": v.damaged_qty,
                "low_stock_threshold": v.low_stock_threshold,
                "target_stock_qty": v.target_stock_qty,
            }
            for v in p.variants
        ],
        "is_active": p.is_active,
        "is_demo": p.is_demo,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def search_products(
    db: Session,
    query: Optional[str] = None,
    category: Optional[str] = None,
    collection: Optional[str] = None,
    include_inactive: bool = False,
) -> List[Dict[str, Any]]:
    q = db.query(Product).options(
        joinedload(Product.category),
        joinedload(Product.collection),
        joinedload(Product.images),
        joinedload(Product.variants),
    )
    if not include_inactive:
        q = q.filter(Product.is_active == True)
    if query:
        from app.services.inventory_service import normalize_search_tokens
        for tok in normalize_search_tokens(query):
            like = f"%{tok}%"
            q = q.filter(or_(Product.name.ilike(like), Product.description.ilike(like), Product.sku_prefix.ilike(like)))
    products = q.order_by(Product.created_at.desc()).all()
    results = [product_to_dict(p) for p in products]
    if category:
        c_low = category.lower()
        results = [r for r in results if r["category"] and c_low in r["category"].lower()]
    if collection:
        col_low = collection.lower()
        results = [r for r in results if r["collection"] and col_low in r["collection"].lower()]
    return results


def _get_or_create_category(db: Session, category_name: str) -> Category:
    existing = db.query(Category).filter(Category.name.ilike(category_name.strip())).first()
    if existing:
        return existing
    cat = Category(
        name=category_name.strip(),
        slug=_slugify(category_name),
        description=f"Category {category_name.strip()} added via AI Agent",
    )
    db.add(cat)
    db.flush()
    return cat


def _get_or_create_collection(db: Session, collection_name: Optional[str], season: Optional[str] = None) -> Optional[Collection]:
    if not collection_name:
        return None
    existing = db.query(Collection).filter(Collection.name.ilike(collection_name.strip())).first()
    if existing:
        return existing
    col = Collection(
        name=collection_name.strip(),
        season=season or "2026 Edition",
        description=f"{collection_name.strip()} collection managed by RK Fashion World AI Agent",
        is_active=True,
    )
    db.add(col)
    db.flush()
    return col


def _unique_sku_prefix(db: Session, name: str) -> str:
    words = [re.sub(r"[^A-Za-z0-9]", "", w).upper() for w in name.split() if w]
    base = "RK-" + "".join(w[:2] for w in words[:3])[:6]
    if len(base) < 5:
        base = "RK-PRD"
    candidate = base
    idx = 1
    while db.query(Product).filter(Product.sku_prefix == candidate).first():
        idx += 1
        candidate = f"{base}{idx}"
    return candidate


def execute_create_product(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a product with images, variants, and initial inventory inside a transaction."""
    settings = db.query(BusinessSettings).first()
    default_low = settings.default_low_stock_threshold if settings else 10
    default_target = settings.default_target_stock if settings else 30

    cat = _get_or_create_category(db, data.get("category") or "Men's Clothing")
    col = _get_or_create_collection(db, data.get("collection"), data.get("season"))
    prefix = _unique_sku_prefix(db, data["name"])

    product = Product(
        sku_prefix=prefix,
        name=data["name"].strip(),
        description=data.get("description") or f"{data['name'].strip()} curated by RK Fashion World.",
        category_id=cat.id,
        collection_id=col.id if col else None,
        retail_price=float(data["retail_price"]),
        wholesale_price=float(data["wholesale_price"]),
        purchase_cost=float(data.get("purchase_cost") or 0.0),
        min_wholesale_qty=int(data.get("min_wholesale_qty") or 10),
        is_active=True,
        is_demo=False,
    )
    db.add(product)
    db.flush()

    image_url = data.get("image_url")
    if not image_url:
        app_settings = get_settings()
        svg_path = app_settings.uploads_dir / "products" / f"{prefix.lower()}.svg"
        image_url = create_garment_svg(svg_path, "shirt", "#14213D", product.name, col.name if col else cat.name)
    db.add(ProductImage(product_id=product.id, image_url=image_url, is_primary=True))

    variants_input = data.get("variants") or []
    if not variants_input:
        raise ValueError("At least one size/color variant is required.")

    created_variants = []
    for v_in in variants_input:
        size = str(v_in["size"]).strip()
        color = str(v_in.get("color") or "Standard").strip()
        qty = int(v_in.get("stock_qty", 0))
        if qty < 0:
            raise ValueError("Initial variant stock quantity cannot be negative.")
        sku_base = f"{prefix}-{re.sub(r'[^A-Z0-9]', '', color.upper())[:3] or 'STD'}-{re.sub(r'[^A-Z0-9]', '', size.upper())}"
        sku = sku_base
        n = 1
        while db.query(ProductVariant).filter(ProductVariant.sku == sku).first():
            n += 1
            sku = f"{sku_base}-{n}"

        variant = ProductVariant(
            product_id=product.id,
            sku=sku,
            size=size,
            color=color,
            stock_qty=qty,
            low_stock_threshold=int(v_in.get("low_stock_threshold", default_low)),
            target_stock_qty=int(v_in.get("target_stock_qty", default_target)),
        )
        db.add(variant)
        db.flush()
        if qty > 0:
            db.add(
                InventoryTransaction(
                    variant_id=variant.id,
                    change_qty=qty,
                    previous_qty=0,
                    new_qty=qty,
                    reason="Initial stock on product creation",
                    reference_type="PRODUCT_CREATE",
                    reference_id=sku,
                )
            )
        created_variants.append(sku)

    db.flush()
    db.refresh(product)
    return {
        "product": product_to_dict(product),
        "affected_records": [f"Product {product.name} ({prefix})"] + created_variants,
        "after_state": product_to_dict(product),
    }


def execute_create_collection(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    collection = _get_or_create_collection(db, data["collection_name"], data.get("season"))
    if data.get("description"):
        collection.description = data["description"]
    created_products = []
    for prod_data in data.get("products", []):
        prod_data["collection"] = collection.name
        res = execute_create_product(db, prod_data)
        created_products.append(res["product"])
    db.flush()
    return {
        "collection": {
            "id": collection.id,
            "name": collection.name,
            "season": collection.season,
            "description": collection.description,
        },
        "created_products": created_products,
        "affected_records": [f"Collection {collection.name}"] + [p["name"] for p in created_products],
    }


def execute_update_product(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    product = db.query(Product).filter(Product.id == data["product_id"]).first()
    if not product:
        raise ValueError(f"Product ID {data['product_id']} not found.")
    before = product_to_dict(product)

    for field in ("name", "description", "retail_price", "wholesale_price", "purchase_cost", "min_wholesale_qty", "is_active"):
        if field in data and data[field] is not None:
            setattr(product, field, data[field])
    if data.get("category"):
        product.category_id = _get_or_create_category(db, data["category"]).id
    if data.get("collection"):
        col = _get_or_create_collection(db, data["collection"])
        product.collection_id = col.id if col else None
    product.updated_at = _now()
    db.flush()
    db.refresh(product)
    after = product_to_dict(product)
    return {
        "product": after,
        "before_state": before,
        "after_state": after,
        "affected_records": [f"Product {product.name} ({product.sku_prefix})"],
    }


def execute_update_product_prices(db: Session, data: Dict[str, Any]) -> Dict[str, Any]:
    """Bulk update retail and/or wholesale prices for matching products."""
    product_ids = data.get("product_ids", [])
    delta_retail = float(data.get("retail_delta", 0.0))
    delta_wholesale = float(data.get("wholesale_delta", 0.0))
    percent_retail = data.get("retail_percent")
    percent_wholesale = data.get("wholesale_percent")

    products = db.query(Product).filter(Product.id.in_(product_ids)).all()
    if not products:
        raise ValueError("No matching products found for price update.")

    before_list = []
    after_list = []
    affected = []
    for p in products:
        before_list.append({"id": p.id, "name": p.name, "retail_price": p.retail_price, "wholesale_price": p.wholesale_price})
        if percent_retail is not None:
            p.retail_price = round(p.retail_price * (1 + float(percent_retail) / 100.0), 2)
        elif delta_retail:
            p.retail_price = max(1.0, round(p.retail_price + delta_retail, 2))
        if percent_wholesale is not None:
            p.wholesale_price = round(p.wholesale_price * (1 + float(percent_wholesale) / 100.0), 2)
        elif delta_wholesale:
            p.wholesale_price = max(1.0, round(p.wholesale_price + delta_wholesale, 2))
        p.updated_at = _now()
        after_list.append({"id": p.id, "name": p.name, "retail_price": p.retail_price, "wholesale_price": p.wholesale_price})
        affected.append(f"{p.name}: Retail Rs.{before_list[-1]['retail_price']} -> Rs.{p.retail_price}")

    db.flush()
    return {
        "updated_count": len(products),
        "before_state": before_list,
        "after_state": after_list,
        "affected_records": affected,
    }


def execute_deactivate_product(db: Session, product_id: int, is_active: bool = False) -> Dict[str, Any]:
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise ValueError(f"Product ID {product_id} not found.")
    prev = product.is_active
    product.is_active = is_active
    product.updated_at = _now()
    db.flush()
    return {
        "product_id": product.id,
        "name": product.name,
        "before_state": {"is_active": prev},
        "after_state": {"is_active": is_active},
        "affected_records": [f"Product {product.name} ({'Activated' if is_active else 'Deactivated'})"],
    }
