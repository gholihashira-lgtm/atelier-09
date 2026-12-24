"""
ATELIER 09 — High-Fashion E-Commerce Relational SQLite Database (WAL mode, strict Foreign Keys, Variant SKU Matrix)
PostgreSQL-compatible Prisma schema mirrored in database/schema.prisma.
"""

import os
import sqlite3
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from shared.utilities.core_security import hash_password

DEFAULT_DB_PATH = str(Path(__file__).resolve().parent / "atelier_09.db")


def get_db_path() -> str:
    return os.environ.get("FASHION_DB_PATH", DEFAULT_DB_PATH)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'CUSTOMER' CHECK(role IN ('CUSTOMER', 'STAFF', 'ADMIN')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    brand TEXT NOT NULL DEFAULT 'ATELIER 09',
    collection TEXT NOT NULL DEFAULT 'AW26 Architectural',
    gender TEXT NOT NULL DEFAULT 'Unisex',
    material TEXT NOT NULL,
    care_instructions TEXT NOT NULL,
    description TEXT NOT NULL,
    price REAL NOT NULL CHECK(price >= 0),
    sale_price REAL DEFAULT NULL,
    image_url TEXT NOT NULL,
    gallery_json TEXT NOT NULL DEFAULT '[]',
    delivery_eta TEXT NOT NULL DEFAULT '2–4 Business Days',
    is_bestseller INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    sku TEXT DEFAULT '',
    name_fa TEXT DEFAULT '',
    description_fa TEXT DEFAULT '',
    mobile_image_url TEXT DEFAULT '',
    is_demo INTEGER DEFAULT 1,
    status TEXT DEFAULT 'PUBLISHED',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS product_variants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    sku TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL,
    color_hex TEXT NOT NULL,
    size TEXT NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
    UNIQUE(product_id, color, size)
);

CREATE TABLE IF NOT EXISTS coupons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    discount_percent REAL NOT NULL CHECK(discount_percent > 0 AND discount_percent <= 75),
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS wishlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(user_id, product_id)
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number TEXT NOT NULL UNIQUE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    customer_name TEXT NOT NULL,
    customer_email TEXT NOT NULL,
    shipping_address TEXT NOT NULL,
    shipping_method TEXT NOT NULL CHECK(shipping_method IN ('STANDARD', 'EXPRESS', 'BOUTIQUE_PICKUP')),
    subtotal REAL NOT NULL,
    discount_amount REAL NOT NULL DEFAULT 0,
    shipping_fee REAL NOT NULL DEFAULT 0,
    total_amount REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'CONFIRMED' CHECK(status IN ('PENDING', 'CONFIRMED', 'PACKED', 'SHIPPED', 'DELIVERED', 'CANCELLED')),
    tracking_code TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    variant_id INTEGER NOT NULL REFERENCES product_variants(id) ON DELETE RESTRICT,
    product_name TEXT NOT NULL,
    color TEXT NOT NULL,
    size TEXT NOT NULL,
    sku TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_price REAL NOT NULL,
    line_total REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    author_name TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_email TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    details TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_fashion_products_cat ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_fashion_variants_prod ON product_variants(product_id);
CREATE INDEX IF NOT EXISTS idx_fashion_orders_user ON orders(user_id);
"""


def init_db() -> None:
    conn = get_connection()
    try:
        conn.executescript(SCHEMA_SQL)
        if not conn.execute("SELECT 1 FROM users WHERE email = ?", ("admin@atelier09.com",)).fetchone():
            conn.execute(
                "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("Camille Laurent (Admin)", "admin@atelier09.com", hash_password("AtelierAdmin!2026"), "ADMIN"),
            )
        if not conn.execute("SELECT 1 FROM users WHERE email = ?", ("client@atelier09.com",)).fetchone():
            conn.execute(
                "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("Soren Lindqvist", "client@atelier09.com", hash_password("AtelierClient!2026"), "CUSTOMER"),
            )

        # All 12 required fashion categories
        cats = [
            ("Men", "men"), ("Women", "women"), ("Accessories", "accessories"), ("Shoes", "shoes"),
            ("Jackets", "jackets"), ("Shirts", "shirts"), ("T-Shirts", "t-shirts"), ("Trousers", "trousers"),
            ("Jeans", "jeans"), ("Dresses", "dresses"), ("Bags", "bags"), ("Seasonal Collection", "seasonal-collection"),
        ]
        for name, slug in cats:
            conn.execute("INSERT OR IGNORE INTO categories (name, slug) VALUES (?, ?)", (name, slug))
        cat_map = {r["slug"]: r["id"] for r in conn.execute("SELECT id, slug FROM categories").fetchall()}

        products = [
            ("jackets", "Architectural Double-Faced Wool Coat", "architectural-wool-coat", "ATELIER 09", "AW26 Architectural", "Women", "100% Virgin Wool", "Dry clean only. Steam gently on reverse.", "Relaxed monolithic silhouette tailored from Italian double-faced virgin wool with concealed horn buttons.", 690.00, 580.00, "/images/fashion_01.webp", '["/images/fashion_01.webp","/images/fashion_06.webp"]', 1),
            ("men", "Sculpted Single-Breasted Tailored Suit", "sculpted-tailored-suit", "ATELIER 09", "AW26 Architectural", "Men", "96% Super 130s Wool, 4% Elastane", "Specialist dry clean.", "Sharp Parisian shoulder line with pleated wide-leg trousers woven in Biella, Italy.", 840.00, None, "/images/fashion_02.webp", '["/images/fashion_02.webp","/images/fashion_08.webp"]', 1),
            ("bags", "Monolith Calfskin Structured Tote", "monolith-calfskin-tote", "ATELIER 09", "Core Uniform", "Unisex", "100% Full-Grain Calfskin", "Wipe with dry cloth; store in cotton dust bag.", "Architectural everyday tote with hand-painted raw edges and suede-lined interior.", 520.00, None, "/images/fashion_03.webp", '["/images/fashion_03.webp","/images/fashion_10.webp"]', 1),
            ("dresses", "Bias-Cut Liquid Silk Column Dress", "liquid-silk-column-dress", "ATELIER 09", "Nocturne Capsule", "Women", "100% Mulberry Silk (22 Momme)", "Cool hand wash or delicate dry clean.", "Floor-grazing bias-cut evening dress draped to follow natural movement without structure.", 460.00, 395.00, "/images/fashion_04.webp", '["/images/fashion_04.webp","/images/fashion_01.webp"]', 1),
            ("shoes", "Atelier Square-Toe Derby Boots", "square-toe-derby-boots", "ATELIER 09", "Core Uniform", "Men", "100% Box Calf Leather", "Condition with neutral leather cream.", "Goodyear-welted minimalist ankle boots with subtle architectural stacked heel.", 490.00, None, "/images/fashion_05.webp", '["/images/fashion_05.webp","/images/fashion_02.webp"]', 0),
            ("seasonal-collection", "Raw Sand Cashmere Belted Trench", "raw-sand-cashmere-trench", "ATELIER 09", "Raw Sand Monolith", "Women", "85% Wool, 15% Mongolian Cashmere", "Dry clean only.", "Fluid storm-flap trench coat in signature Raw Sand tone with tonal belt.", 760.00, None, "/images/fashion_06.webp", '["/images/fashion_06.webp","/images/fashion_07.webp"]', 1),
            ("shirts", "Heavyweight Ribbed Cashmere Knit", "ribbed-cashmere-knit", "ATELIER 09", "Raw Sand Monolith", "Unisex", "100% Grade-A Cashmere", "Hand wash cold, dry flat.", "7-gauge sculptural ribbed sweater engineered for warmth without bulk.", 340.00, 290.00, "/images/fashion_07.webp", '["/images/fashion_07.webp","/images/fashion_08.webp"]', 1),
            ("t-shirts", "Structured Supima Cotton Boxy Tee", "supima-cotton-boxy-tee", "ATELIER 09", "Core Uniform", "Unisex", "100% Organic Supima Cotton (280gsm)", "Machine wash cold inside out.", "Dense architectural jersey tee with mock-rib neckline and dropped shoulder.", 95.00, None, "/images/fashion_08.webp", '["/images/fashion_08.webp","/images/fashion_09.webp"]', 0),
            ("jeans", "Selvedge Wide-Leg Architectural Denim", "selvedge-wide-denim", "ATELIER 09", "Core Uniform", "Unisex", "100% Japanese 14oz Cotton Selvedge", "Wash infrequently in cold water.", "High-rise raw indigo and washed chalk selvedge denim cut with a clean straight fall.", 260.00, None, "/images/fashion_09.webp", '["/images/fashion_09.webp","/images/fashion_02.webp"]', 0),
            ("trousers", "Double-Pleated Virgin Wool Trousers", "pleated-wool-trousers", "ATELIER 09", "AW26 Architectural", "Men", "100% Cool Wool", "Dry clean recommended.", "Tailored wide-leg trousers featuring crisp front pleats and horn button closure.", 295.00, None, "/images/fashion_10.webp", '["/images/fashion_10.webp","/images/fashion_05.webp"]', 0),
            ("accessories", "Brushed Cashmere Architectural Scarf", "brushed-cashmere-scarf", "ATELIER 09", "Nocturne Capsule", "Unisex", "100% Recycled Cashmere", "Dry clean or cold hand wash.", "Oversized blanket-weight scarf finished with subtle tonal fringe.", 185.00, 155.00, "/images/fashion_11.webp", '["/images/fashion_11.webp","/images/fashion_03.webp"]', 0),
            ("women", "Minimalist Poplin Oversized Atelier Shirt", "poplin-atelier-shirt", "ATELIER 09", "Core Uniform", "Women", "100% Compact Organic Cotton Poplin", "Machine wash 30°C, warm iron.", "Crisp architectural shirting with elongated cuffs and hidden placket.", 210.00, None, "/images/fashion_12.webp", '["/images/fashion_12.webp","/images/fashion_04.webp"]', 0),
        ]

        for cat_slug, name, slug, brand, coll, gender, mat, care, desc, price, sale, img, gal, best in products:
            conn.execute(
                """INSERT OR IGNORE INTO products
                (category_id, name, slug, brand, collection, gender, material, care_instructions, description, price, sale_price, image_url, gallery_json, is_bestseller)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (cat_map[cat_slug], name, slug, brand, coll, gender, mat, care, desc, price, sale, img, gal, best),
            )

        # Seed strict per-(color, size) SKU inventory matrix
        if conn.execute("SELECT COUNT(*) FROM product_variants").fetchone()[0] == 0:
            prod_rows = conn.execute("SELECT id, slug FROM products").fetchall()
            color_sets = [
                ("Obsidian", "#111111"),
                ("Chalk", "#F2EFE9"),
                ("Raw Sand", "#C9B9A6"),
            ]
            sizes = ["XS", "S", "M", "L", "XL"]
            for p in prod_rows:
                for c_idx, (cname, chex) in enumerate(color_sets):
                    for s_idx, sz in enumerate(sizes):
                        # Make one deterministic out-of-stock SKU per product for real OOS testing
                        stock = 0 if (c_idx == 2 and sz == "XL") else (3 + (p["id"] + s_idx) % 9)
                        sku = f"A09-{p['id']:02d}-{cname[:3].upper()}-{sz}"
                        conn.execute(
                            "INSERT OR IGNORE INTO product_variants (product_id, sku, color, color_hex, size, stock) VALUES (?, ?, ?, ?, ?, ?)",
                            (p["id"], sku, cname, chex, sz, stock),
                        )

        conn.execute("INSERT OR IGNORE INTO coupons (code, discount_percent) VALUES ('ATELIER10', 10.0)")
        conn.execute("INSERT OR IGNORE INTO coupons (code, discount_percent) VALUES ('VIP20', 20.0)")

        if conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0:
            conn.execute("INSERT INTO reviews (product_id, author_name, rating, comment, created_at) VALUES (1, 'Margaux D.', 5, 'Impeccable drape and weight. True Parisian tailoring with zero unnecessary branding.', '2026-12-19')")
            conn.execute("INSERT INTO reviews (product_id, author_name, rating, comment, created_at) VALUES (4, 'Nadia K.', 5, 'The 22-momme mulberry silk moves beautifully. Size guide measurements were exact.', '2026-12-21')")

        if conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            v = conn.execute("SELECT * FROM product_variants WHERE product_id = 1 AND stock > 0 LIMIT 1").fetchone()
            conn.execute(
                """INSERT INTO orders (order_number, user_id, customer_name, customer_email, shipping_address, shipping_method, subtotal, total_amount, status, tracking_code)
                VALUES ('A09-2026-5001', 2, 'Soren Lindqvist', 'client@atelier09.com', '18 Rue de Turenne, Paris', 'EXPRESS', 580.00, 580.00, 'SHIPPED', 'DHL-884120')"""
            )
            conn.execute(
                """INSERT INTO order_items (order_id, product_id, variant_id, product_name, color, size, sku, quantity, unit_price, line_total)
                VALUES (1, 1, ?, 'Architectural Double-Faced Wool Coat', ?, ?, ?, 1, 580.00, 580.00)""",
                (v["id"], v["color"], v["size"], v["sku"]),
            )
        conn.commit()
    finally:
        conn.close()
