import os
import secrets
from fastapi import FastAPI, Header, HTTPException, Depends, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from .db import engine, Session, Base
from .models import Product, CartLine, Favorite, Order, OrderLine, Review, Notice, Points

Base.metadata.create_all(engine)
app = FastAPI(title="Integrated Store")
STATIC = os.path.join(os.path.dirname(__file__), "static")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
SHIPPING_FEE = float(os.environ.get("SHIPPING_FEE", "5"))
FREE_SHIPPING_OVER = float(os.environ.get("FREE_SHIPPING_OVER", "100"))
FLOW = ["placed", "packed", "shipped", "delivered"]


def db():
    s = Session()
    try:
        yield s
    finally:
        s.close()


def need_staff(x_admin_token: str = Header(default="")):
    if not ADMIN_TOKEN or x_admin_token != ADMIN_TOKEN:
        raise HTTPException(401, "staff token required")


def who(x_customer: str = Header(default="")):
    if len(x_customer) < 8 or len(x_customer) > 40:
        raise HTTPException(400, "X-Customer header (8-40 chars) required")
    return x_customer


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=60)
    price: float = Field(gt=0)
    stock: int = Field(ge=0)
    description: str = Field(default="", max_length=2000)


class CartIn(BaseModel):
    product_id: int
    qty: int = Field(ge=0, le=99)  # 0 removes the line


class CheckoutIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    address: str = Field(min_length=1, max_length=300)
    use_points: bool = False


class StatusIn(BaseModel):
    status: str


class ReviewIn(BaseModel):
    product_id: int
    stars: int = Field(ge=1, le=5)
    text: str = Field(default="", max_length=500)


def rating(s, pid):
    avg, n = s.execute(select(func.avg(Review.stars), func.count(Review.id)).where(Review.product_id == pid)).one()
    return {"avg": round(avg, 2) if avg else None, "count": n}


def pcard(s, p):
    return {"id": p.id, "name": p.name, "category": p.category, "price": p.price, "stock": p.stock, "description": p.description, "reviews": rating(s, p.id)}


def cart_view(s, cid):
    lines = s.scalars(select(CartLine).where(CartLine.cart == cid).order_by(CartLine.id)).all()
    items, sub = [], 0.0
    for l in lines:
        p = s.get(Product, l.product_id)
        items.append({"product_id": p.id, "name": p.name, "price": p.price, "qty": l.qty, "line": round(p.price * l.qty, 2)})
        sub += p.price * l.qty
    sub = round(sub, 2)
    ship = 0.0 if (not items or sub >= FREE_SHIPPING_OVER) else SHIPPING_FEE
    return {"items": items, "subtotal": sub, "shipping": ship, "total": round(sub + ship, 2)}


def notify(s, cid, text):
    s.add(Notice(customer=cid, text=text))


@app.get("/health")
def health(s=Depends(db)):
    return {"status": "ok", "products": s.scalar(select(func.count(Product.id)))}


@app.get("/api/products")
def products(q: str | None = None, category: str | None = None, max_price: float | None = Query(default=None, gt=0), s=Depends(db)):
    st = select(Product).order_by(Product.id)
    if q:
        st = st.where(Product.name.ilike(f"%{q}%"))
    if category:
        st = st.where(func.lower(Product.category) == category.lower())
    if max_price:
        st = st.where(Product.price <= max_price)
    return [pcard(s, p) for p in s.scalars(st)]


@app.get("/api/categories")
def categories(s=Depends(db)):
    return sorted(set(s.scalars(select(Product.category))))


@app.get("/api/products/{pid}")
def product(pid: int, s=Depends(db)):
    p = s.get(Product, pid)
    if not p:
        raise HTTPException(404, "product not found")
    r = pcard(s, p)
    r["review_list"] = [{"stars": x.stars, "text": x.text} for x in s.scalars(select(Review).where(Review.product_id == pid).order_by(Review.id.desc()).limit(20))]
    return r


@app.post("/api/products", dependencies=[Depends(need_staff)])
def add_product(b: ProductIn, s=Depends(db)):
    p = Product(**b.model_dump())
    s.add(p)
    s.commit()
    return {"id": p.id}


@app.get("/api/cart")
def get_cart(c=Depends(who), s=Depends(db)):
    return cart_view(s, c)


@app.post("/api/cart")
def set_cart(b: CartIn, c=Depends(who), s=Depends(db)):
    p = s.get(Product, b.product_id)
    if not p:
        raise HTTPException(404, "product not found")
    if b.qty > p.stock:
        raise HTTPException(409, f"only {p.stock} in stock")
    line = s.scalars(select(CartLine).where(CartLine.cart == c, CartLine.product_id == p.id)).first()
    if b.qty == 0:
        if line:
            s.delete(line)
    elif line:
        line.qty = b.qty
    else:
        s.add(CartLine(cart=c, product_id=p.id, qty=b.qty))
    s.commit()
    return cart_view(s, c)


@app.post("/api/favorites/{pid}")
def fav(pid: int, c=Depends(who), s=Depends(db)):
    if not s.get(Product, pid):
        raise HTTPException(404, "product not found")
    f = s.scalars(select(Favorite).where(Favorite.customer == c, Favorite.product_id == pid)).first()
    if f:
        s.delete(f)
        on = False
    else:
        s.add(Favorite(customer=c, product_id=pid))
        on = True
    s.commit()
    return {"favorite": on}


@app.get("/api/favorites")
def favs(c=Depends(who), s=Depends(db)):
    return [pcard(s, s.get(Product, f.product_id)) for f in s.scalars(select(Favorite).where(Favorite.customer == c))]


@app.post("/api/checkout")
def checkout(b: CheckoutIn, c=Depends(who), s=Depends(db)):
    lines = s.scalars(select(CartLine).where(CartLine.cart == c)).all()
    if not lines:
        raise HTTPException(409, "cart is empty")
    for l in lines:
        p = s.get(Product, l.product_id)
        if l.qty > p.stock:
            raise HTTPException(409, f"{p.name}: only {p.stock} in stock")
    v = cart_view(s, c)
    total = v["total"]
    pts = s.get(Points, c)
    discount = 0.0
    if b.use_points and pts and pts.balance > 0:
        discount = round(min(pts.balance / 10, total), 2)  # 10 points = 1 currency unit
        pts.balance -= int(round(discount * 10))
        total = round(total - discount, 2)
    o = Order(code=secrets.token_hex(4).upper(), customer=c, name=b.name, address=b.address, subtotal=v["subtotal"], shipping=v["shipping"], total=total)
    s.add(o)
    s.flush()
    for l in lines:
        p = s.get(Product, l.product_id)
        p.stock -= l.qty
        s.add(OrderLine(order_id=o.id, product_id=p.id, qty=l.qty, price=p.price))
        s.delete(l)
    notify(s, c, f"Order {o.code} placed, total {total}")
    s.commit()
    return {"code": o.code, "subtotal": o.subtotal, "shipping": o.shipping, "points_discount": discount, "total": total}


@app.get("/api/orders/{code}")
def order(code: str, c=Depends(who), s=Depends(db)):
    o = s.scalars(select(Order).where(Order.code == code.upper())).first()
    if not o or o.customer != c:
        raise HTTPException(404, "order not found")
    ls = s.scalars(select(OrderLine).where(OrderLine.order_id == o.id)).all()
    return {"code": o.code, "status": o.status, "total": o.total, "shipping": o.shipping,
            "items": [{"product_id": l.product_id, "name": s.get(Product, l.product_id).name, "qty": l.qty, "price": l.price} for l in ls]}


@app.post("/api/orders/{code}/status", dependencies=[Depends(need_staff)])
def set_status(code: str, b: StatusIn, s=Depends(db)):
    o = s.scalars(select(Order).where(Order.code == code.upper())).first()
    if not o:
        raise HTTPException(404, "order not found")
    if b.status not in FLOW or FLOW.index(b.status) != FLOW.index(o.status) + 1:
        raise HTTPException(409, f"next status after {o.status} must be {FLOW[min(FLOW.index(o.status) + 1, 3)]}")
    o.status = b.status
    notify(s, o.customer, f"Order {o.code} is now {b.status}")
    if b.status == "delivered":
        pts = s.get(Points, o.customer) or Points(customer=o.customer, balance=0)
        pts.balance += int(o.subtotal)  # 1 point per currency unit of goods
        s.merge(pts)
    s.commit()
    return {"code": o.code, "status": o.status}


@app.post("/api/orders/{code}/review")
def review(code: str, b: ReviewIn, c=Depends(who), s=Depends(db)):
    o = s.scalars(select(Order).where(Order.code == code.upper())).first()
    if not o or o.customer != c:
        raise HTTPException(404, "order not found")
    if o.status != "delivered":
        raise HTTPException(409, "reviews open after delivery")
    if not s.scalars(select(OrderLine).where(OrderLine.order_id == o.id, OrderLine.product_id == b.product_id)).first():
        raise HTTPException(409, "product is not in this order")
    if s.scalars(select(Review).where(Review.order_id == o.id, Review.product_id == b.product_id)).first():
        raise HTTPException(409, "already reviewed")
    s.add(Review(order_id=o.id, product_id=b.product_id, stars=b.stars, text=b.text))
    s.commit()
    return product(b.product_id, s)["reviews"]


@app.get("/api/me")
def me(c=Depends(who), s=Depends(db)):
    p = s.get(Points, c)
    ns = s.scalars(select(Notice).where(Notice.customer == c).order_by(Notice.id.desc()).limit(20)).all()
    return {"points": p.balance if p else 0, "notifications": [n.text for n in ns]}


@app.get("/api/admin/orders", dependencies=[Depends(need_staff)])
def admin_orders(s=Depends(db)):
    return [{"code": o.code, "name": o.name, "status": o.status, "total": o.total} for o in s.scalars(select(Order).order_by(Order.id.desc()).limit(100))]


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC), name="static")
