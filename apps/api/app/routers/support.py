"""Customer Support Center: In-app tickets, replies, and Knowledge Base FAQs."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import SupportTicket, SupportTicketMessage, User, now_utc

router = APIRouter(prefix="/support", tags=["Support Center"])

KB_ARTICLES = [
    {
        "id": "kb-getting-started",
        "category": "Getting Started",
        "title": "Creating your first AI Agent in RENO AI",
        "summary": "Step-by-step guide to configuring prompts, models, knowledge documents, and channels.",
        "body": "Navigate to Agent Builder, select a role template or start from scratch, connect an AI provider key in Settings -> AI Providers, upload PDF/DOCX knowledge files, and publish to Web Chat or WhatsApp.",
    },
    {
        "id": "kb-billing-quotas",
        "category": "Billing & Plans",
        "title": "How plan limits and billing cycles work",
        "summary": "Understand agent, message, token, and team member limits across Free through Enterprise.",
        "body": "Each organization has a live usage meter under Billing & Plans. Upgrades take effect once payment is confirmed via Stripe or Razorpay webhooks. Cancellations remain active until the end of the current billing period.",
    },
    {
        "id": "kb-security-mfa",
        "category": "Security & Compliance",
        "title": "Enabling Two-Factor Authentication (TOTP MFA)",
        "summary": "Protect your workspace with any authenticator app and manage active sessions.",
        "body": "Open Security Center, click Enable MFA, scan or copy the TOTP secret into Google Authenticator or 1Password, and verify the 6-digit code. You can also inspect login history and revoke any active session.",
    },
    {
        "id": "kb-api-webhooks",
        "category": "Developer & API",
        "title": "Authenticating with the RENO AI Public API",
        "summary": "Generate scoped API keys, rotate credentials, and verify signed webhooks.",
        "body": "Create a scoped API key in the Developer Portal, pass it as Authorization: Bearer rno_..., and rotate keys regularly. Outbound webhooks include HMAC signatures for payload verification.",
    },
]


@router.get("/kb")
def list_kb_articles():
    return KB_ARTICLES


@router.get("/tickets")
def list_tickets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(SupportTicket).where(SupportTicket.agency_id == user.agency_id).order_by(SupportTicket.updated_at.desc())
    ).all()
    return [
        {
            "id": str(t.id),
            "subject": t.subject,
            "category": t.category,
            "priority": t.priority,
            "status": t.status,
            "created_at": t.created_at,
            "updated_at": t.updated_at,
        }
        for t in rows
    ]


class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=255)
    category: str = Field(default="technical", pattern=r"^(billing|technical|bug|feature_request|account|other)$")
    priority: str = Field(default="medium", pattern=r"^(low|medium|high|urgent)$")
    message: str = Field(min_length=5, max_length=4000)


@router.post("/tickets", status_code=status.HTTP_201_CREATED)
def create_ticket(payload: TicketCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ticket = SupportTicket(
        agency_id=user.agency_id,
        user_id=user.id,
        subject=payload.subject.strip(),
        category=payload.category,
        priority=payload.priority,
        status="open",
    )
    db.add(ticket)
    db.flush()
    msg = SupportTicketMessage(
        ticket_id=ticket.id,
        sender_id=user.id,
        is_staff=False,
        body=payload.message.strip(),
    )
    db.add(msg)
    db.commit()
    db.refresh(ticket)
    return {"id": str(ticket.id), "subject": ticket.subject, "status": ticket.status, "created_at": ticket.created_at}


@router.get("/tickets/{ticket_id}")
def get_ticket_detail(ticket_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ticket = db.scalar(select(SupportTicket).where(SupportTicket.id == ticket_id, SupportTicket.agency_id == user.agency_id))
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    msgs = db.scalars(
        select(SupportTicketMessage).where(SupportTicketMessage.ticket_id == ticket.id).order_by(SupportTicketMessage.created_at)
    ).all()
    return {
        "id": str(ticket.id),
        "subject": ticket.subject,
        "category": ticket.category,
        "priority": ticket.priority,
        "status": ticket.status,
        "created_at": ticket.created_at,
        "messages": [
            {"id": str(m.id), "is_staff": m.is_staff, "body": m.body, "created_at": m.created_at}
            for m in msgs
        ],
    }


class TicketReply(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


@router.post("/tickets/{ticket_id}/messages", status_code=status.HTTP_201_CREATED)
def reply_ticket(ticket_id: uuid.UUID, payload: TicketReply, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ticket = db.scalar(select(SupportTicket).where(SupportTicket.id == ticket_id, SupportTicket.agency_id == user.agency_id))
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    msg = SupportTicketMessage(
        ticket_id=ticket.id,
        sender_id=user.id,
        is_staff=False,
        body=payload.body.strip(),
    )
    ticket.updated_at = now_utc()
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return {"id": str(msg.id), "is_staff": msg.is_staff, "body": msg.body, "created_at": msg.created_at}
