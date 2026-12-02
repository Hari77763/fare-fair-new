"""Help centre: FAQ, rule-based chatbot with human escalation, tickets. The bot never promises refunds or outcomes."""
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user, optional_user, rate_limit
from app.models import SupportTicket
from app.services.notify import audit, notify

router = APIRouter(tags=["support"])

FAQ = [
    {"id": "fee", "q": "Does FareFair charge a fee?", "a": "No. FareFair does not add a platform fee. The price shown is the seller's total: base fare, taxes and the seller's mandatory fees, and the price breakdown is always visible."},
    {"id": "seller", "q": "Who sells my ticket?", "a": "The seller named on the offer, an airline or a travel agency. FareFair compares fares and, for real suppliers, sends you to the seller to book. The seller's terms apply."},
    {"id": "trusted", "q": "What does 'trusted' mean?", "a": "A seller is trusted only when we have enough evidence (price accuracy, booking completion, complaints, refund support, identity checks) and its score passes our threshold. Sellers without enough evidence show 'Not yet rated'. Trust is never for sale."},
    {"id": "verified", "q": "What does 'Verified' mean on a price?", "a": "The supplier confirmed that price recently. Older prices show 'Needs refresh' and are re-checked before booking. 'Unavailable' means the supplier no longer offers it."},
    {"id": "simulated", "q": "Are these real flights and prices?", "a": "Results labelled 'Simulated' come from demonstration suppliers and cannot be booked as real tickets. Results from connected real suppliers show their source and when they were fetched."},
    {"id": "refund", "q": "How do refunds work?", "a": "The refund depends on the fare rules and the seller. The cancellation quote shows the estimated refund and fees before you confirm. Refund timing depends on your payment method and bank."},
    {"id": "change", "q": "Can I change my booking?", "a": "If the fare allows changes, you can request one from your booking. The seller confirms the fee and fare difference before anything changes."},
    {"id": "selftransfer", "q": "What is a self-transfer?", "a": "Two separate tickets joined through a connecting airport. You collect and re-check baggage, and if the first flight is late the airline is not obliged to rebook you on the second."},
    {"id": "alerts", "q": "How do price alerts work?", "a": "Set a target price. We check periodically and tell you when the lowest total we can see is at or below it. Prices can change before you book."},
    {"id": "data", "q": "How is my data protected?", "a": "Connections use HTTPS, passport numbers are encrypted at rest, and we only share traveller details with the seller when you book. See the privacy policy."},
]

HUMAN = re.compile(r"\b(human|agent|person|representative|complaint|legal|lawyer|consumer court|fraud|scam|stuck|urgent|emergency)\b", re.I)
REFUND_PROMISE = re.compile(r"\b(refund|cancel|money back|chargeback)\b", re.I)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=500)


def _score(q: str, item: dict) -> int:
    words = set(re.findall(r"[a-z]{3,}", q.lower()))
    return len(words & set(re.findall(r"[a-z]{3,}", (item["q"] + " " + item["a"]).lower())))


@router.get("/support/faq")
def faq():
    return FAQ


@router.post("/support/chat")
def chat(p: ChatIn, request: Request):
    rate_limit(request, 20, "chat")
    if HUMAN.search(p.message):
        return {"reply": "I will pass you to our support team. Please open a ticket with your booking reference and they will respond by email.",
                "escalate": True, "sources": []}
    ranked = sorted(FAQ, key=lambda i: _score(p.message, i), reverse=True)
    best = next(i for i in FAQ if i["id"] == "refund") if REFUND_PROMISE.search(p.message) else ranked[0]
    if best["id"] != "refund" and _score(p.message, best) < 2:
        return {"reply": "I could not find a clear answer in our help articles. You can browse the topics below or contact support.",
                "escalate": True, "sources": []}
    reply = best["a"]
    if REFUND_PROMISE.search(p.message):
        reply += " I cannot promise a specific refund. The amount is confirmed from your booking's fare rules and the seller."
    return {"reply": reply, "escalate": False, "sources": [{"id": best["id"], "title": best["q"]}]}


class TicketIn(BaseModel):
    email: EmailStr
    category: str = Field(pattern="^(booking|payment|refund|change|technical|feedback|other)$")
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=10, max_length=4000)
    booking_reference: str | None = Field(None, max_length=12)


def ticket_out(t: SupportTicket) -> dict:
    return {"id": t.id, "category": t.category, "priority": t.priority, "subject": t.subject, "message": t.message, "status": t.status,
            "booking_reference": t.booking_reference, "outcome": t.outcome, "email": t.email, "created_at": t.created_at.isoformat()}


@router.post("/support/tickets")
def create_ticket(p: TicketIn, request: Request, db: Session = Depends(get_db), user=Depends(optional_user)):
    rate_limit(request, 5, "ticket")
    t = SupportTicket(user_id=user.id if user else None, email=p.email, category=p.category, subject=p.subject, message=p.message,
                      booking_reference=p.booking_reference, priority="high" if p.category in ("payment", "refund") else "normal")
    db.add(t)
    db.flush()
    notify(db, user_id=user.id if user else None, to=p.email, kind="ticket_received", subject=f"We received your request #{t.id}",
           body="Thanks for contacting FareFair support. We will reply by email. This message does not confirm any refund or change.")
    db.commit()
    return ticket_out(t)


@router.get("/support/tickets")
def my_tickets(user=Depends(current_user), db: Session = Depends(get_db)):
    return [ticket_out(t) for t in db.scalars(select(SupportTicket).where(SupportTicket.user_id == user.id).order_by(SupportTicket.id.desc()))]


_ = (HTTPException, audit)
