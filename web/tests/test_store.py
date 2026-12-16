import os, sys
os.environ["DATABASE_URL"] = "sqlite:///./test_store.db"
os.environ["ADMIN_TOKEN"] = "t"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from fastapi.testclient import TestClient
from app.main import app

c = TestClient(app)
A = {"X-Admin-Token": "t"}
U = {"X-Customer": "customer-one"}


def test_auth_and_customer_header():
    assert c.post("/api/products", json={"name": "x", "category": "c", "price": 1, "stock": 1}).status_code == 401
    assert c.get("/api/cart").status_code == 400


def test_full_flow():
    p = c.post("/api/products", headers=A, json={"name": "Lamp", "category": "Home", "price": 40, "stock": 5}).json()["id"]
    q = c.post("/api/products", headers=A, json={"name": "Rug", "category": "Home", "price": 70, "stock": 1}).json()["id"]
    assert [x["name"] for x in c.get("/api/products?q=lam").json()] == ["Lamp"]
    assert len(c.get("/api/products?category=home&max_price=50").json()) == 1
    assert c.post("/api/cart", headers=U, json={"product_id": q, "qty": 2}).status_code == 409
    v = c.post("/api/cart", headers=U, json={"product_id": p, "qty": 2}).json()
    assert v["subtotal"] == 80 and v["shipping"] == 5 and v["total"] == 85
    v = c.post("/api/cart", headers=U, json={"product_id": q, "qty": 1}).json()
    assert v["subtotal"] == 150 and v["shipping"] == 0
    assert c.post("/api/favorites/%d" % p, headers=U).json()["favorite"] is True
    assert len(c.get("/api/favorites", headers=U).json()) == 1
    o = c.post("/api/checkout", headers=U, json={"name": "A", "address": "B"}).json()
    assert o["total"] == 150
    assert c.get("/api/cart", headers=U).json()["items"] == []
    assert c.post("/api/cart", headers=U, json={"product_id": q, "qty": 1}).status_code == 409  # sold out
    code = o["code"]
    assert c.get(f"/api/orders/{code}", headers={"X-Customer": "customer-two"}).status_code == 404
    assert c.post(f"/api/orders/{code}/review", headers=U, json={"product_id": p, "stars": 5}).status_code == 409
    assert c.post(f"/api/orders/{code}/status", headers=A, json={"status": "shipped"}).status_code == 409
    for st in ["packed", "shipped", "delivered"]:
        assert c.post(f"/api/orders/{code}/status", headers=A, json={"status": st}).status_code == 200
    assert c.get("/api/me", headers=U).json()["points"] == 150
    r = c.post(f"/api/orders/{code}/review", headers=U, json={"product_id": p, "stars": 4, "text": "ok"}).json()
    assert r == {"avg": 4.0, "count": 1}
    assert c.post(f"/api/orders/{code}/review", headers=U, json={"product_id": p, "stars": 4}).status_code == 409
    c.post("/api/cart", headers=U, json={"product_id": p, "qty": 1})
    o2 = c.post("/api/checkout", headers=U, json={"name": "A", "address": "B", "use_points": True}).json()
    assert o2["points_discount"] == 15 and o2["total"] == 30  # 40 + 5 shipping - 15
    assert c.get("/api/me", headers=U).json()["points"] == 0
    assert len(c.get("/api/me", headers=U).json()["notifications"]) >= 5


def test_index_bilingual():
    html = c.get("/").text
    assert "Delivery details" in html  # keeps CI grep parity
    assert "is-lang" in html and "document.documentElement.dir" in html
    assert "المنتجات" in html and "أضف إلى السلة" in html and "تأكيد الطلب" in html
    assert 'value="packed"' in html and 'value="delivered"' in html  # status values stay stable across languages
    assert "Staff tools" in html and "أدوات الموظفين" in html
