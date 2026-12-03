"""Payments service: charges a customer for an order.

There's no real bank here: every card is approved, except the test card
4000 0000 0000 0002, which is always declined. Only callers that send the
right API key (the shared secret) are allowed in.
"""
import os
import uuid

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Payments service")

API_KEY = os.environ.get("PAYMENTS_API_KEY", "")
DECLINED_CARD = "4000000000000002"


class PaymentRequest(BaseModel):
    order_id: int
    amount: int = Field(gt=0)  # in rupees
    card_number: str


@app.get("/health")
def health():
    return {"status": "ok", "service": "payments"}


@app.post("/payments")
def take_payment(payment: PaymentRequest, x_api_key: str = Header(default="")):
    if not API_KEY or x_api_key != API_KEY:
        print("payments: rejected a request with a wrong or missing API key")
        raise HTTPException(status_code=401, detail="wrong or missing API key")

    status = "declined" if payment.card_number == DECLINED_CARD else "approved"
    print(f"payments: order {payment.order_id}, {payment.amount} rupees, {status}")
    return {"payment_id": str(uuid.uuid4()), "order_id": payment.order_id, "status": status}
