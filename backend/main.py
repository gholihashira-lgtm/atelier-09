"""
ATELIER 09 — Independent Full-Stack High-Fashion E-Commerce Backend (Port 3002)
Strict per-(Color x Size) SKU inventory control inside SQLite ACID transactions,
multi-facet catalog filtering, wishlist, reviews, checkout, coupons, SEO & Admin RBAC.
"""

import json
import secrets
import sys
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BASE_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from database.db import get_connection, init_db
from shared.utilities.core_security import (
    SlidingWindowRateLimiter,
    create_token,
    decode_token,
    extract_token,
    hash_password,
    require_admin,
    require_user,
    sanitize_text,
    set_auth_cookie,
    verify_password,
)

init_db()

app = FastAPI(title="ATELIER 09 API", version="1.0.0")

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response
rate_limiter = SlidingWindowRateLimiter(max_requests=120, window_seconds=60)

app.mount("/images", StaticFiles(directory=str(BASE_DIR / "public" / "images")), name="images")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "frontend")), name="static")


class RegisterIn(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=180)
    password: str = Field(..., min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class CartOrderItemIn(BaseModel):
    variant_id: int
    quantity: int = Field(..., ge=1, le=20)


class OrderCreateIn(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=120)
    customer_email: str = Field(..., min_length=5, max_length=180)
    shipping_address: str = Field(..., min_length=5, max_length=300)
    shipping_method: str = Field(..., pattern="^(STANDARD|EXPRESS|BOUTIQUE_PICKUP)$")
    coupon_code: str = Field("", max_length=40)
    items: List[CartOrderItemIn] = Field(..., min_length=1)


class ReviewIn(BaseModel):
    product_id: int
    author_name: str = Field(..., min_length=2, max_length=80)
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(..., min_length=5, max_length=800)


class AdminVariantStockIn(BaseModel):
    stock: int = Field(..., ge=0, le=10000)


class AdminOrderUpdateIn(BaseModel):
    status: str = Field(..., pattern="^(PENDING|CONFIRMED|PACKED|SHIPPED|DELIVERED|CANCELLED)$")
    tracking_code: Optional[str] = None


# ---------------- Auth ----------------

@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterIn, request: Request, response: Response):
    rate_limiter.check(request.client.host if request.client else "local")
    email = payload.email.strip().lower()
    if "@" not in email:
        raise HTTPException(status_code=422, detail="Invalid email address.")
    conn = get_connection()
    try:
        if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise HTTPException(status_code=409, detail="Email already registered.")
        cur = conn.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, 'CUSTOMER')",
            (sanitize_text(payload.full_name, 120), email, hash_password(payload.password)),
        )
        conn.commit()
        token = create_token({"sub": cur.lastrowid, "email": email, "role": "CUSTOMER", "name": sanitize_text(payload.full_name, 120)})
        set_auth_cookie(response, token, "atelier_session")
        return {"user": {"id": cur.lastrowid, "full_name": sanitize_text(payload.full_name, 120), "email": email, "role": "CUSTOMER"}, "token": token}
    finally:
        conn.close()


@app.post("/api/auth/login")
def login(payload: LoginIn, request: Request, response: Response):
    rate_limiter.check(request.client.host if request.client else "local")
    conn = get_connection()
    try:
        u = conn.execute("SELECT * FROM users WHERE email = ?", (payload.email.strip().lower(),)).fetchone()
        if not u or not verify_password(payload.password, u["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        token = create_token({"sub": u["id"], "email": u["email"], "role": u["role"], "name": u["full_name"]})
        set_auth_cookie(response, token, "atelier_session")
        return {"user": {"id": u["id"], "full_name": u["full_name"], "email": u["email"], "role": u["role"]}, "token": token}
    finally:
        conn.close()


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie("atelier_session", path="/")
    return {"status": "logged_out"}



@app.get("/api/auth/session")
def get_session(request: Request):
    try:
        user = require_user(request, "atelier_session")
        return {"authenticated": True, "user": user}
    except HTTPException:
        return {"authenticated": False, "user": None}

@app.get("/api/auth/me")
def me(request: Request):
    return {"user": require_user(request, "atelier_session")}


# ---------------- Catalog & Multi-Facet Filters ----------------

@app.get("/api/categories")
def list_categories():
    conn = get_connection()
    try:
        return {"categories": [dict(r) for r in conn.execute("SELECT * FROM categories ORDER BY id").fetchall()]}
    finally:
        conn.close()


@app.get("/api/products")
def list_products(
    category: Optional[str] = None,
    collection: Optional[str] = None,
    size: Optional[str] = None,
    color: Optional[str] = None,
    material: Optional[str] = None,
    in_stock: Optional[bool] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    q: Optional[str] = None,
    sort: str = Query(default="featured"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=24, ge=1, le=200),
):
    conn = get_connection()
    try:
        need_pv = bool((size and size != "all") or (color and color != "all") or in_stock)
        join_pv = "LEFT JOIN product_variants pv ON pv.product_id = p.id" if need_pv else ""
        where_sql = f"""
            FROM products p
            JOIN categories c ON c.id = p.category_id
            {join_pv}
            WHERE p.is_active = 1
        """
        params = []
        if category and category != "all":
            where_sql += " AND (c.slug = ? OR LOWER(p.gender) = ?)"
            params.extend([category.lower(), category.lower()])
        if collection and collection != "all":
            where_sql += " AND p.collection = ?"
            params.append(collection)
        if size and size != "all":
            where_sql += " AND pv.size = ? AND pv.stock > 0"
            params.append(size)
        if color and color != "all":
            where_sql += " AND LOWER(pv.color) = ?"
            params.append(color.lower())
        if material and material != "all":
            where_sql += " AND LOWER(p.material) LIKE ?"
            params.append(f"%{material.lower()}%")
        if in_stock:
            where_sql += " AND pv.stock > 0"
        if min_price is not None:
            where_sql += " AND COALESCE(p.sale_price, p.price) >= ?"
            params.append(min_price)
        if max_price is not None:
            where_sql += " AND COALESCE(p.sale_price, p.price) <= ?"
            params.append(max_price)
        if q:
            like = f"%{q.strip()}%"
            where_sql += " AND (p.name LIKE ? OR p.name_fa LIKE ? OR p.description LIKE ? OR p.description_fa LIKE ? OR p.material LIKE ? OR p.collection LIKE ? OR p.sku LIKE ?)"
            params.extend([like, like, like, like, like, like, like])

        total = conn.execute("SELECT COUNT(DISTINCT p.id) " + where_sql, params).fetchone()[0]
        order_map = {
            "featured": "p.id <= 12 DESC, p.is_bestseller DESC, p.id ASC",
            "price_asc": "COALESCE(p.sale_price, p.price) ASC",
            "price_desc": "COALESCE(p.sale_price, p.price) DESC",
            "newest": "p.id DESC",
        }
        offset = (page - 1) * limit
        sql = f"SELECT DISTINCT p.*, c.name AS category_name, c.slug AS category_slug {where_sql} ORDER BY {order_map.get(sort, 'p.id ASC')} LIMIT ? OFFSET ?"
        prods = [dict(r) for r in conn.execute(sql, params + [limit, offset]).fetchall()]
        for p in prods:
            variants = conn.execute("SELECT * FROM product_variants WHERE product_id = ? ORDER BY id", (p["id"],)).fetchall()
            p["variants"] = [dict(v) for v in variants]
            p["gallery"] = json.loads(p["gallery_json"])
            p["total_stock"] = sum(v["stock"] for v in p["variants"])
        total_pages = max(1, (total + limit - 1) // limit)
        return {"products": prods, "total": total, "page": page, "limit": limit, "total_pages": total_pages}
    finally:
        conn.close()


@app.get("/api/products/{slug}")
def get_product(slug: str):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT p.*, c.name AS category_name, c.slug AS category_slug FROM products p JOIN categories c ON c.id = p.category_id WHERE p.slug = ? AND p.is_active = 1",
            (slug,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Product not found.")
        p = dict(row)
        p["variants"] = [dict(v) for v in conn.execute("SELECT * FROM product_variants WHERE product_id = ? ORDER BY id", (p["id"],)).fetchall()]
        p["gallery"] = json.loads(p["gallery_json"])
        revs = [dict(r) for r in conn.execute("SELECT * FROM reviews WHERE product_id = ? ORDER BY id DESC", (p["id"],)).fetchall()]
        return {"product": p, "reviews": revs}
    finally:
        conn.close()


# ---------------- Wishlist & Reviews ----------------

@app.get("/api/wishlist")
def get_wishlist(request: Request):
    user = require_user(request, "atelier_session")
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT p.* FROM wishlists w JOIN products p ON p.id = w.product_id WHERE w.user_id = ? ORDER BY w.id DESC",
            (user["sub"],),
        ).fetchall()
        return {"wishlist": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.post("/api/wishlist/{product_id}")
def toggle_wishlist(product_id: int, request: Request):
    user = require_user(request, "atelier_session")
    conn = get_connection()
    try:
        existing = conn.execute("SELECT id FROM wishlists WHERE user_id = ? AND product_id = ?", (user["sub"], product_id)).fetchone()
        if existing:
            conn.execute("DELETE FROM wishlists WHERE id = ?", (existing["id"],))
            conn.commit()
            return {"status": "removed", "product_id": product_id}
        conn.execute("INSERT INTO wishlists (user_id, product_id) VALUES (?, ?)", (user["sub"], product_id))
        conn.commit()
        return {"status": "added", "product_id": product_id}
    finally:
        conn.close()


@app.post("/api/reviews", status_code=201)
def create_review(payload: ReviewIn):
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO reviews (product_id, author_name, rating, comment) VALUES (?, ?, ?, ?)",
            (payload.product_id, sanitize_text(payload.author_name, 80), payload.rating, sanitize_text(payload.comment, 800)),
        )
        conn.commit()
        return {"review_id": cur.lastrowid, "status": "published"}
    finally:
        conn.close()


# ---------------- Strict Per-SKU Checkout & Orders ----------------

@app.post("/api/orders", status_code=201)
def create_order(payload: OrderCreateIn, request: Request):
    rate_limiter.check(request.client.host if request.client else "local")
    if "@" not in payload.customer_email:
        raise HTTPException(status_code=422, detail="Valid email required.")
    token = extract_token(request, "atelier_session")
    user_payload = decode_token(token) if token else None
    user_id = user_payload.get("sub") if user_payload else None

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        # Aggregate requested quantity per variant_id to prevent split-line overselling
        qty_by_variant = {}
        for item in payload.items:
            qty_by_variant[item.variant_id] = qty_by_variant.get(item.variant_id, 0) + item.quantity

        subtotal = 0.0
        resolved = []
        for variant_id, total_qty in qty_by_variant.items():
            row = conn.execute(
                """SELECT pv.*, p.name AS product_name, p.price, p.sale_price
                   FROM product_variants pv JOIN products p ON p.id = pv.product_id
                   WHERE pv.id = ? AND p.is_active = 1""",
                (variant_id,),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail=f"Variant ID {variant_id} not found.")
            if row["stock"] < total_qty:
                raise HTTPException(
                    status_code=409,
                    detail=f"Insufficient stock for {row['product_name']} ({row['color']} / {row['size']}). Available: {row['stock']}.",
                )
            unit_price = float(row["sale_price"] if row["sale_price"] is not None else row["price"])
            line_total = round(unit_price * total_qty, 2)
            subtotal = round(subtotal + line_total, 2)
            resolved.append((row, total_qty, unit_price, line_total))

        discount_amount = 0.0
        if payload.coupon_code.strip():
            coup = conn.execute("SELECT * FROM coupons WHERE UPPER(code) = ? AND is_active = 1", (payload.coupon_code.strip().upper(),)).fetchone()
            if not coup:
                raise HTTPException(status_code=422, detail="Invalid or expired discount code.")
            discount_amount = round(subtotal * (float(coup["discount_percent"]) / 100.0), 2)

        shipping_fee = 0.0 if (payload.shipping_method == "BOUTIQUE_PICKUP" or subtotal >= 400.0) else (25.0 if payload.shipping_method == "EXPRESS" else 12.0)
        total_amount = round(max(0.0, subtotal - discount_amount + shipping_fee), 2)
        order_number = f"A09-2026-{secrets.randbelow(9000) + 1000}"
        tracking_code = f"AT9-{secrets.token_hex(3).upper()}"

        cur = conn.execute(
            """INSERT INTO orders
            (order_number, user_id, customer_name, customer_email, shipping_address, shipping_method, subtotal, discount_amount, shipping_fee, total_amount, status, tracking_code)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'CONFIRMED', ?)""",
            (
                order_number, user_id, sanitize_text(payload.customer_name, 120),
                payload.customer_email.strip().lower(), sanitize_text(payload.shipping_address, 300),
                payload.shipping_method, subtotal, discount_amount, shipping_fee, total_amount, tracking_code,
            ),
        )
        order_id = cur.lastrowid
        for row, qty, unit_price, line_total in resolved:
            conn.execute(
                """INSERT INTO order_items (order_id, product_id, variant_id, product_name, color, size, sku, quantity, unit_price, line_total)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (order_id, row["product_id"], row["id"], row["product_name"], row["color"], row["size"], row["sku"], qty, unit_price, line_total),
            )
            conn.execute("UPDATE product_variants SET stock = stock - ? WHERE id = ?", (qty, row["id"]))

        conn.commit()
        return {
            "order": {
                "id": order_id, "order_number": order_number, "tracking_code": tracking_code,
                "subtotal": subtotal, "discount_amount": discount_amount,
                "shipping_fee": shipping_fee, "total_amount": total_amount, "status": "CONFIRMED",
            }
        }
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()


@app.get("/api/orders/my")
def my_orders(request: Request):
    user = require_user(request, "atelier_session")
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? OR LOWER(customer_email) = ? ORDER BY id DESC",
            (user["sub"], user["email"].lower()),
        ).fetchall()
        return {"orders": [dict(r) for r in rows]}
    finally:
        conn.close()


# ---------------- Admin Dashboard & Inventory Management ----------------

@app.get("/api/admin/dashboard")
def admin_dashboard(request: Request):
    require_admin(request, "atelier_session")
    conn = get_connection()
    try:
        revenue = conn.execute("SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE status != 'CANCELLED'").fetchone()[0]
        order_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        customer_count = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'CUSTOMER'").fetchone()[0]
        low_stock = conn.execute(
            """SELECT pv.id, pv.sku, pv.color, pv.size, pv.stock, p.name AS product_name
               FROM product_variants pv JOIN products p ON p.id = pv.product_id
               WHERE pv.stock <= 3 ORDER BY pv.stock ASC LIMIT 20"""
        ).fetchall()
        orders = conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 20").fetchall()
        return {
            "kpis": {"total_revenue": round(float(revenue), 2), "total_orders": order_count, "total_customers": customer_count, "low_stock_skus": len(low_stock)},
            "low_stock_alerts": [dict(r) for r in low_stock],
            "recent_orders": [dict(r) for r in orders],
        }
    finally:
        conn.close()


@app.patch("/api/admin/variants/{variant_id}/stock")
def admin_update_stock(variant_id: int, payload: AdminVariantStockIn, request: Request):
    admin = require_admin(request, "atelier_session")
    conn = get_connection()
    try:
        if not conn.execute("SELECT 1 FROM product_variants WHERE id = ?", (variant_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Variant not found.")
        conn.execute("UPDATE product_variants SET stock = ? WHERE id = ?", (payload.stock, variant_id))
        conn.execute("INSERT INTO audit_logs (actor_email, action, entity, details) VALUES (?, 'UPDATE_STOCK', 'VARIANT', ?)", (admin["email"], f"Variant #{variant_id} -> {payload.stock}"))
        conn.commit()
        return {"status": "updated", "variant_id": variant_id, "stock": payload.stock}
    finally:
        conn.close()


@app.patch("/api/admin/orders/{order_id}")
def admin_update_order(order_id: int, payload: AdminOrderUpdateIn, request: Request):
    admin = require_admin(request, "atelier_session")
    conn = get_connection()
    try:
        existing = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Order not found.")
        trk = payload.tracking_code if payload.tracking_code is not None else existing["tracking_code"]
        conn.execute("UPDATE orders SET status = ?, tracking_code = ? WHERE id = ?", (payload.status, sanitize_text(trk, 60), order_id))
        conn.execute("INSERT INTO audit_logs (actor_email, action, entity, details) VALUES (?, 'UPDATE_ORDER', 'ORDER', ?)", (admin["email"], f"Order #{order_id} -> {payload.status}"))
        conn.commit()
        return {"status": "updated", "order_id": order_id, "new_status": payload.status}
    finally:
        conn.close()


# ---------------- SEO & Frontend ----------------

@app.get("/robots.txt", response_class=PlainTextResponse)
def robots():
    return "User-agent: *\nAllow: /\nDisallow: /api/admin/\nSitemap: http://localhost:3002/sitemap.xml\n"


@app.get("/sitemap.xml", response_class=Response)
def sitemap():
    return Response(
        content='<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>http://localhost:3002/</loc></url></urlset>',
        media_type="application/xml",
    )


@app.get("/i18n_boost.css")
def serve_i18n_css():
    return FileResponse(str(BASE_DIR / "frontend" / "i18n_boost.css"), media_type="text/css")


@app.get("/i18n_boost.js")
def serve_i18n_js():
    return FileResponse(str(BASE_DIR / "frontend" / "i18n_boost.js"), media_type="application/javascript")


@app.get("/health")
def health():
    return {"status": "ok", "service": "atelier-09", "port": 3002}


@app.get("/", response_class=HTMLResponse)
def serve_home():
    return FileResponse(str(BASE_DIR / "frontend" / "index.html"))

def _s7_fashion_price_lookup(conn, product_id, variant_id):
    row = conn.execute("SELECT name, COALESCE(sale_price, price) AS eff_price FROM products WHERE id=? AND is_active=1", (product_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")
    if variant_id:
        v = conn.execute("SELECT stock FROM product_variants WHERE id=? AND product_id=?", (variant_id, product_id)).fetchone()
        stock = int(v["stock"]) if v else 0
    else:
        v = conn.execute("SELECT COALESCE(SUM(stock), 0) AS s FROM product_variants WHERE product_id=?", (product_id,)).fetchone()
        stock = int(v["s"]) if v else 0
    return row["name"], float(row["eff_price"]), stock

import sys as _s7_sys
for _s7_shared_cand in (Path(__file__).resolve().parents[1] / "shared", Path(__file__).resolve().parents[2] / "shared"):
    if _s7_shared_cand.exists() and str(_s7_shared_cand) not in _s7_sys.path:
        _s7_sys.path.insert(0, str(_s7_shared_cand))
from utilities.global_commerce_routes import create_global_commerce_router as _create_gc_router
app.include_router(_create_gc_router("fashion", get_connection, require_admin, _s7_fashion_price_lookup))
