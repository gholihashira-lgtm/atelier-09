"""
ATELIER 09 — Comprehensive Automated Test Suite (21 Functional, Multi-Variant Inventory & Security Scenarios)
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BASE_DIR.parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(BASE_DIR))

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["FASHION_DB_PATH"] = _tmp_db.name

from fastapi.testclient import TestClient
from backend.main import app


class TestAtelier09Suite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_01_health_and_homepage_seo(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("ATELIER 09", r.text)
        self.assertIn("ClothingStore", r.text)

    def test_02_robots_and_sitemap(self):
        self.assertEqual(self.client.get("/robots.txt").status_code, 200)
        self.assertEqual(self.client.get("/sitemap.xml").status_code, 200)

    def test_03_all_12_required_categories_exist(self):
        cats = {c["name"] for c in self.client.get("/api/categories").json()["categories"]}
        for req in ["Men", "Women", "Accessories", "Shoes", "Jackets", "Shirts", "T-Shirts", "Trousers", "Jeans", "Dresses", "Bags", "Seasonal Collection"]:
            self.assertIn(req, cats)

    def test_04_list_products_with_variant_matrix(self):
        prods = self.client.get("/api/products").json()["products"]
        self.assertGreaterEqual(len(prods), 12)
        self.assertGreaterEqual(len(prods[0]["variants"]), 10)

    def test_05_multi_facet_filter_material_and_price(self):
        prods = self.client.get("/api/products?material=Cashmere&max_price=400").json()["products"]
        self.assertTrue(len(prods) >= 1)
        self.assertTrue(all("cashmere" in p["material"].lower() for p in prods))

    def test_06_filter_by_color_and_size(self):
        prods = self.client.get("/api/products?color=Obsidian&size=M&in_stock=true").json()["products"]
        self.assertTrue(len(prods) >= 1)

    def test_07_search_and_sort_price_asc(self):
        prods = self.client.get("/api/products?sort=price_asc").json()["products"]
        prices = [p["sale_price"] if p["sale_price"] else p["price"] for p in prods]
        self.assertEqual(prices, sorted(prices))

    def test_08_product_detail_and_404(self):
        self.assertEqual(self.client.get("/api/products/architectural-wool-coat").status_code, 200)
        self.assertEqual(self.client.get("/api/products/missing-garment").status_code, 404)

    def test_09_register_login_and_wishlist_toggle(self):
        c = TestClient(app)
        reg = c.post("/api/auth/register", json={"full_name": "Elena Rostova", "email": "elena@example.com", "password": "Password!2026"})
        self.assertEqual(reg.status_code, 201)
        w1 = c.post("/api/wishlist/1")
        self.assertEqual(w1.json()["status"], "added")
        self.assertEqual(len(c.get("/api/wishlist").json()["wishlist"]), 1)
        w2 = c.post("/api/wishlist/1")
        self.assertEqual(w2.json()["status"], "removed")

    def test_10_out_of_stock_variant_blocked(self):
        # Raw Sand XL is seeded with stock = 0
        p = self.client.get("/api/products/architectural-wool-coat").json()["product"]
        oos = next(v for v in p["variants"] if v["stock"] == 0)
        r = self.client.post("/api/orders", json={
            "customer_name": "OOS Buyer", "customer_email": "oos@example.com",
            "shipping_address": "10 Rue Saint-Honore", "shipping_method": "STANDARD",
            "items": [{"variant_id": oos["id"], "quantity": 1}],
        })
        self.assertEqual(r.status_code, 409)

    def test_11_multi_variant_same_product_inventory_isolation(self):
        p = self.client.get("/api/products/architectural-wool-coat").json()["product"]
        v1, v2 = [v for v in p["variants"] if v["stock"] >= 2][:2]
        s1_before, s2_before = v1["stock"], v2["stock"]
        r = self.client.post("/api/orders", json={
            "customer_name": "Multi SKU", "customer_email": "multi@example.com",
            "shipping_address": "15 Avenue Montaigne", "shipping_method": "EXPRESS",
            "coupon_code": "ATELIER10",
            "items": [{"variant_id": v1["id"], "quantity": 1}, {"variant_id": v2["id"], "quantity": 2}],
        })
        self.assertEqual(r.status_code, 201)
        p_after = self.client.get("/api/products/architectural-wool-coat").json()["product"]
        v1_after = next(v for v in p_after["variants"] if v["id"] == v1["id"])
        v2_after = next(v for v in p_after["variants"] if v["id"] == v2["id"])
        self.assertEqual(v1_after["stock"], s1_before - 1)
        self.assertEqual(v2_after["stock"], s2_before - 2)

    def test_12_split_line_overselling_same_variant_blocked(self):
        p = self.client.get("/api/products/sculpted-tailored-suit").json()["product"]
        v = next(x for x in p["variants"] if x["stock"] > 0)
        r = self.client.post("/api/orders", json={
            "customer_name": "Split Tester", "customer_email": "split@example.com",
            "shipping_address": "22 Bond St", "shipping_method": "STANDARD",
            "items": [{"variant_id": v["id"], "quantity": v["stock"]}, {"variant_id": v["id"], "quantity": 1}],
        })
        self.assertEqual(r.status_code, 409)

    def test_13_invalid_coupon_rejected(self):
        p = self.client.get("/api/products/supima-cotton-boxy-tee").json()["product"]
        v = next(x for x in p["variants"] if x["stock"] > 0)
        r = self.client.post("/api/orders", json={
            "customer_name": "Bad Code", "customer_email": "b@example.com",
            "shipping_address": "99 Mercer St", "shipping_method": "STANDARD",
            "coupon_code": "INVALIDCODE",
            "items": [{"variant_id": v["id"], "quantity": 1}],
        })
        self.assertEqual(r.status_code, 422)

    def test_14_free_shipping_threshold_applied(self):
        p = self.client.get("/api/products/monolith-calfskin-tote").json()["product"]  # $520 >= $400
        v = next(x for x in p["variants"] if x["stock"] > 0)
        r = self.client.post("/api/orders", json={
            "customer_name": "VIP Ship", "customer_email": "vip@example.com",
            "shipping_address": "5th Ave NY", "shipping_method": "EXPRESS",
            "items": [{"variant_id": v["id"], "quantity": 1}],
        })
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["order"]["shipping_fee"], 0.0)

    def test_15_review_submission_and_xss_protection(self):
        r = self.client.post("/api/reviews", json={"product_id": 1, "author_name": "<img src=x onerror=alert(1)>", "rating": 5, "comment": "Superb tailoring."})
        self.assertEqual(r.status_code, 201)
        revs = self.client.get("/api/products/architectural-wool-coat").json()["reviews"]
        self.assertTrue(any("&lt;img" in x["author_name"] for x in revs))

    def test_16_admin_rbac_enforced(self):
        c = TestClient(app)
        self.assertEqual(c.get("/api/admin/dashboard").status_code, 401)
        c.post("/api/auth/login", json={"email": "client@atelier09.com", "password": "AtelierClient!2026"})
        self.assertEqual(c.get("/api/admin/dashboard").status_code, 403)

    def test_17_admin_dashboard_and_sku_restock(self):
        c = TestClient(app)
        c.post("/api/auth/login", json={"email": "admin@atelier09.com", "password": "AtelierAdmin!2026"})
        dash = c.get("/api/admin/dashboard")
        self.assertEqual(dash.status_code, 200)
        low = dash.json()["low_stock_alerts"][0]
        upd = c.patch(f"/api/admin/variants/{low['id']}/stock", json={"stock": 25})
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["stock"], 25)

    def test_18_admin_order_status_update(self):
        c = TestClient(app)
        c.post("/api/auth/login", json={"email": "admin@atelier09.com", "password": "AtelierAdmin!2026"})
        r = c.patch("/api/admin/orders/1", json={"status": "DELIVERED", "tracking_code": "DHL-999"})
        self.assertEqual(r.status_code, 200)

    def test_19_user_order_history(self):
        c = TestClient(app)
        c.post("/api/auth/login", json={"email": "client@atelier09.com", "password": "AtelierClient!2026"})
        r = c.get("/api/orders/my")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json()["orders"]), 1)

    def test_20_empty_items_rejected(self):
        r = self.client.post("/api/orders", json={
            "customer_name": "None", "customer_email": "n@example.com",
            "shipping_address": "1 Main St", "shipping_method": "STANDARD", "items": []
        })
        self.assertEqual(r.status_code, 422)

    def test_21_webp_assets_served(self):
        r = self.client.get("/images/fashion_01.webp")
        self.assertEqual(r.status_code, 200)
        self.assertIn("image/webp", r.headers.get("content-type", ""))



    def test_22_session2_lookbook_and_modals(self):
        html = self.client.get("/").text
        self.assertIn("ordersModal", html)
        self.assertIn("a9MobileBar", html)
        self.assertIn("fashion_18.webp", html)

    def test_23_responsive_css_and_reduced_motion(self):
        css = self.client.get("/static/styles.css").text
        self.assertIn("@media (max-width: 768px)", css)
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn(".a9-mobile-bar", css)

    def test_24_expanded_webp_library_served(self):
        for name in ("fashion_18.webp", "fashion_40.webp", "fashion_40_mobile.webp", "fashion_40_thumb.webp"):
            r = self.client.get(f"/images/{name}")
            self.assertEqual(r.status_code, 200, f"Missing {name}")

    def test_25_live_review_submission_persists(self):
        r = self.client.post("/api/reviews", json={
            "product_id": 1, "author_name": "Claire D.", "rating": 5, "comment": "Impeccable drape and wool weight."
        })
        self.assertEqual(r.status_code, 201)

    def test_26_unauthenticated_my_orders_rejected(self):
        c = TestClient(app)
        r = c.get("/api/orders/my")
        self.assertEqual(r.status_code, 401)


    def test_27_security_headers_present(self):
        r = self.client.get("/health")
        self.assertEqual(r.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(r.headers.get("x-frame-options"), "DENY")
        self.assertEqual(r.headers.get("referrer-policy"), "strict-origin-when-cross-origin")

    def test_28_full_54_source_webp_library_served(self):
        for name in ("fashion_54.webp", "fashion_54_mobile.webp", "fashion_54_thumb.webp"):
            r = self.client.get(f"/images/{name}")
            self.assertEqual(r.status_code, 200, f"Missing {name}")

    def test_29_sqli_search_payload_safe(self):
        r = self.client.get("/api/products?q=' UNION SELECT 1,2,3 --")
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.json().get("products"), list)

    def test_30_logout_clears_session(self):
        c = TestClient(app)
        c.post("/api/auth/login", json={"email": "client@atelier09.com", "password": "AtelierClient!2026"})
        self.assertEqual(c.get("/api/auth/me").status_code, 200)
        c.post("/api/auth/logout")
        self.assertEqual(c.get("/api/auth/me").status_code, 401)

    def test_31_seo_meta_and_structured_data(self):
        html = self.client.get("/").text
        self.assertIn('name="description"', html)
        self.assertIn('application/ld+json', html)

    def test_32_negative_quantity_rejected(self):
        r = self.client.post("/api/orders", json={
            "customer_name": "Neg", "customer_email": "n@example.com",
            "shipping_address": "1 Rue de Rivoli", "shipping_method": "STANDARD",
            "items": [{"variant_id": 1, "quantity": -1}]
        })
        self.assertIn(r.status_code, (400, 422))

    def test_33_unauthenticated_wishlist_rejected(self):
        c = TestClient(app)
        self.assertEqual(c.get("/api/wishlist").status_code, 401)

    def test_34_invalid_login_rejected(self):
        r = self.client.post("/api/auth/login", json={"email": "client@atelier09.com", "password": "WrongPassword!"})
        self.assertEqual(r.status_code, 401)

    def test_35_research_100_plus_brands_documented(self):
        txt = (Path(__file__).resolve().parents[2] / "research" / "fashion-research.md").read_text(encoding="utf-8")
        self.assertIn("| 103 |", txt)

if __name__ == "__main__":
    unittest.main(verbosity=2)
