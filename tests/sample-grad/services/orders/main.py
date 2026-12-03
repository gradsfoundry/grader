"""Orders service: lists products, takes orders, and asks payments to charge for them.

Settings come from environment variables (see .env.example):
  PRODUCTS_FILE     where the product list is (a CSV file)
  PAYMENTS_URL      where the payments service is
  PAYMENTS_API_KEY  the shared secret payments expects
  DATABASE_URL      where orders are saved
"""
import csv
import os

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

PRODUCTS_FILE = os.environ.get("PRODUCTS_FILE", "../../data/products.csv")
PAYMENTS_URL = os.environ.get("PAYMENTS_URL", "http://localhost:8001")
PAYMENTS_API_KEY = os.environ.get("PAYMENTS_API_KEY", "")
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///orders.db")

app = FastAPI(title="Orders service")


# ---- The database: one table, "orders" ----

class Base(DeclarativeBase):
    pass


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int]
    quantity: Mapped[int]
    total: Mapped[int]
    status: Mapped[str]


engine = create_engine(DATABASE_URL)
Base.metadata.create_all(engine)


# ---- The products, read from the CSV file ----

def load_products():
    with open(PRODUCTS_FILE, newline="", encoding="utf-8") as f:
        return {int(row["id"]): {"id": int(row["id"]), "name": row["name"], "price": int(row["price"])}
                for row in csv.DictReader(f)}


PRODUCTS = load_products()


# ---- The API ----

class OrderRequest(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    card_number: str


def as_dict(order):
    return {"id": order.id, "product_id": order.product_id, "quantity": order.quantity,
            "total": order.total, "status": order.status}


@app.get("/health")
def health():
    return {"status": "ok", "service": "orders"}


@app.get("/products")
def list_products():
    return list(PRODUCTS.values())


@app.post("/orders", status_code=201)
def place_order(request: OrderRequest):
    product = PRODUCTS.get(request.product_id)
    if product is None:
        raise HTTPException(status_code=404, detail=f"no product with id {request.product_id}")
    total = product["price"] * request.quantity

    with Session(engine) as db:
        order = Order(product_id=request.product_id, quantity=request.quantity, total=total, status="new")
        db.add(order)
        db.commit()

        payment = charge(order.id, total, request.card_number)
        order.status = "paid" if payment["status"] == "approved" else "payment declined"
        db.commit()
        print(f"orders: order {order.id}, {request.quantity} x {product['name']}, {total} rupees, {order.status}")
        return as_dict(order)


@app.get("/orders/{order_id}")
def get_order(order_id: int):
    with Session(engine) as db:
        order = db.get(Order, order_id)
        if order is None:
            raise HTTPException(status_code=404, detail=f"no order with id {order_id}")
        return as_dict(order)


def charge(order_id, amount, card_number):
    """Ask the payments service to charge the customer."""
    try:
        r = httpx.post(f"{PAYMENTS_URL}/payments", timeout=5,
                       headers={"X-API-Key": PAYMENTS_API_KEY},
                       json={"order_id": order_id, "amount": amount, "card_number": card_number})
    except httpx.HTTPError as e:
        print(f"orders: couldn't reach payments at {PAYMENTS_URL}: {e}")
        raise HTTPException(status_code=502, detail="payments service unreachable")
    if r.status_code != 200:
        print(f"orders: payments said {r.status_code}: {r.text}")
        raise HTTPException(status_code=502, detail=f"payments service said {r.status_code}")
    return r.json()
