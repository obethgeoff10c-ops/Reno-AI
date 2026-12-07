"""Phase 9 Scale & Trust router: API keys, webhooks, privacy toolkit, abuse defense, commerce, and Prometheus metrics."""

from __future__ import annotations

import secrets
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import (
    AbuseEvent,
    Agent,
    ApiKey,
    Client,
    CommerceOrder,
    Contact,
    Conversation,
    Message,
    OutboundWebhook,
    PrivacyPolicy,
    User,
    WebhookDelivery,
)
from ..security import encrypt_secret
from ..services.scale_trust import (
    build_payment_link,
    dispatch_webhook,
    erase_contact_pii,
    export_contact_bundle,
    generate_api_key,
)

router = APIRouter(prefix="/phase9", tags=["phase9"])


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    client_id: Optional[uuid.UUID] = None
    scopes: list[str] = Field(default_factory=lambda: ["read", "write"])


class WebhookCreate(BaseModel):
    url: str = Field(..., min_length=8, max_length=2048)
    client_id: Optional[uuid.UUID] = None
    events: list[str] = Field(default_factory=lambda: ["message.created", "lead.qualified", "booking.confirmed"])


class PrivacyPolicyUpsert(BaseModel):
    retention_days: int = Field(default=365, ge=7, le=3650)
    mask_pii_in_exports: bool = True


class AbuseEventCreate(BaseModel):
    client_id: Optional[uuid.UUID] = None
    contact_id: Optional[uuid.UUID] = None
    event_type: str = Field(..., min_length=2, max_length=40)
    severity: str = Field(default="medium")
    details: dict = Field(default_factory=dict)


class OrderCreate(BaseModel):
    client_id: uuid.UUID
    contact_id: Optional[uuid.UUID] = None
    customer_name: str = ""
    items: list[dict] = Field(default_factory=list)
    currency: str = "INR"
    total_amount: float = Field(..., ge=0.0)
    payment_provider: str = Field(default="upi")
    upi_vpa: str = "merchant@upi"


# ── Public API Keys ───────────────────────────────────────────────────────────


@router.get("/api-keys")
def list_api_keys(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = list(
        db.scalars(select(ApiKey).where(ApiKey.agency_id == user.agency_id).order_by(ApiKey.created_at.desc()))
    )
    return [
        {
            "id": str(k.id),
            "name": k.name,
            "key_prefix": k.key_prefix,
            "scopes": k.scopes,
            "is_active": k.is_active,
            "created_at": k.created_at.isoformat(),
        }
        for k in rows
    ]


@router.post("/api-keys", status_code=201)
def create_api_key(payload: ApiKeyCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    plaintext, prefix, digest = generate_api_key()
    key = ApiKey(
        agency_id=user.agency_id,
        client_id=payload.client_id,
        name=payload.name,
        key_prefix=prefix,
        key_hash=digest,
        scopes=payload.scopes,
    )
    db.add(key)
    db.commit()
    db.refresh(key)
    return {"id": str(key.id), "name": key.name, "key_prefix": key.key_prefix, "api_key": plaintext}


@router.delete("/api-keys/{key_id}")
def revoke_api_key(key_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    key = db.scalar(select(ApiKey).where(ApiKey.id == key_id, ApiKey.agency_id == user.agency_id))
    if key is None:
        raise HTTPException(status_code=404, detail="API key not found")
    key.is_active = False
    db.commit()
    return {"id": str(key.id), "is_active": False}


# ── Outbound Webhooks ─────────────────────────────────────────────────────────


@router.get("/webhooks")
def list_webhooks(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = list(
        db.scalars(
            select(OutboundWebhook)
            .where(OutboundWebhook.agency_id == user.agency_id)
            .order_by(OutboundWebhook.created_at.desc())
        )
    )
    return [
        {"id": str(w.id), "url": w.url, "events": w.events, "is_active": w.is_active, "created_at": w.created_at.isoformat()}
        for w in rows
    ]


@router.post("/webhooks", status_code=201)
def create_webhook(payload: WebhookCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    raw_secret = f"whsec_{secrets.token_hex(16)}"
    wh = OutboundWebhook(
        agency_id=user.agency_id,
        client_id=payload.client_id,
        url=payload.url,
        secret_enc=encrypt_secret(raw_secret),
        events=payload.events,
    )
    db.add(wh)
    db.commit()
    db.refresh(wh)
    return {"id": str(wh.id), "url": wh.url, "events": wh.events, "signing_secret": raw_secret}


@router.get("/webhooks/deliveries")
def list_webhook_deliveries(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = list(
        db.scalars(
            select(WebhookDelivery)
            .where(WebhookDelivery.agency_id == user.agency_id)
            .order_by(WebhookDelivery.created_at.desc())
            .limit(50)
        )
    )
    return [
        {
            "id": str(d.id),
            "webhook_id": str(d.webhook_id),
            "event_type": d.event_type,
            "status_code": d.status_code,
            "status": d.status,
            "attempts": d.attempts,
            "created_at": d.created_at.isoformat(),
        }
        for d in rows
    ]


@router.post("/webhooks/{webhook_id}/test")
def test_webhook(webhook_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    wh = db.scalar(
        select(OutboundWebhook).where(OutboundWebhook.id == webhook_id, OutboundWebhook.agency_id == user.agency_id)
    )
    if wh is None:
        raise HTTPException(status_code=404, detail="Webhook not found")
    delivery = dispatch_webhook(
        db,
        webhook=wh,
        event_type="webhook.test",
        payload={"event": "webhook.test", "webhook_id": str(wh.id)},
    )
    return {"delivery_id": str(delivery.id), "status": delivery.status, "status_code": delivery.status_code}


# ── Privacy & Compliance (GDPR / DPDP) ────────────────────────────────────────


@router.get("/privacy/{client_id}")
def get_privacy_policy(client_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    client = db.scalar(select(Client).where(Client.id == client_id, Client.agency_id == user.agency_id))
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")
    pol = db.scalar(select(PrivacyPolicy).where(PrivacyPolicy.client_id == client_id))
    return {
        "client_id": str(client_id),
        "retention_days": pol.retention_days if pol else 365,
        "mask_pii_in_exports": pol.mask_pii_in_exports if pol else True,
    }


@router.post("/privacy/{client_id}")
def upsert_privacy_policy(
    client_id: uuid.UUID,
    payload: PrivacyPolicyUpsert,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    client = db.scalar(select(Client).where(Client.id == client_id, Client.agency_id == user.agency_id))
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")
    pol = db.scalar(select(PrivacyPolicy).where(PrivacyPolicy.client_id == client_id))
    if pol is None:
        pol = PrivacyPolicy(agency_id=user.agency_id, client_id=client_id)
        db.add(pol)
    pol.retention_days = payload.retention_days
    pol.mask_pii_in_exports = payload.mask_pii_in_exports
    db.commit()
    return {"client_id": str(client_id), "retention_days": pol.retention_days, "mask_pii_in_exports": pol.mask_pii_in_exports}


@router.get("/privacy/contacts/{contact_id}/export")
def export_contact(contact_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    contact = db.scalar(
        select(Contact)
        .join(Client, Contact.client_id == Client.id)
        .where(Contact.id == contact_id, Client.agency_id == user.agency_id)
    )
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return export_contact_bundle(db, agency_id=user.agency_id, contact=contact)


@router.post("/privacy/contacts/{contact_id}/erase")
def erase_contact(contact_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    contact = db.scalar(
        select(Contact)
        .join(Client, Contact.client_id == Client.id)
        .where(Contact.id == contact_id, Client.agency_id == user.agency_id)
    )
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    return erase_contact_pii(db, agency_id=user.agency_id, contact=contact)


# ── Abuse & Fraud Defense ─────────────────────────────────────────────────────


@router.get("/abuse-events")
def list_abuse_events(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = list(
        db.scalars(
            select(AbuseEvent)
            .where(AbuseEvent.agency_id == user.agency_id)
            .order_by(AbuseEvent.created_at.desc())
            .limit(100)
        )
    )
    return [
        {
            "id": str(e.id),
            "event_type": e.event_type,
            "severity": e.severity,
            "details": e.details,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]


@router.post("/abuse-events", status_code=201)
def create_abuse_event(
    payload: AbuseEventCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    ev = AbuseEvent(
        agency_id=user.agency_id,
        client_id=payload.client_id,
        contact_id=payload.contact_id,
        event_type=payload.event_type,
        severity=payload.severity,
        details=payload.details,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return {"id": str(ev.id), "event_type": ev.event_type, "severity": ev.severity}


# ── Commerce Agent Kit ────────────────────────────────────────────────────────


@router.get("/orders")
def list_orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = list(
        db.scalars(
            select(CommerceOrder)
            .where(CommerceOrder.agency_id == user.agency_id)
            .order_by(CommerceOrder.created_at.desc())
            .limit(100)
        )
    )
    return [
        {
            "id": str(o.id),
            "client_id": str(o.client_id),
            "customer_name": o.customer_name,
            "items": o.items,
            "currency": o.currency,
            "total_amount": o.total_amount,
            "payment_provider": o.payment_provider,
            "payment_link": o.payment_link,
            "status": o.status,
            "created_at": o.created_at.isoformat(),
        }
        for o in rows
    ]


@router.post("/orders", status_code=201)
def create_order(payload: OrderCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    client = db.scalar(select(Client).where(Client.id == payload.client_id, Client.agency_id == user.agency_id))
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")
    order = CommerceOrder(
        agency_id=user.agency_id,
        client_id=client.id,
        contact_id=payload.contact_id,
        customer_name=payload.customer_name,
        items=payload.items,
        currency=payload.currency,
        total_amount=payload.total_amount,
        payment_provider=payload.payment_provider,
    )
    db.add(order)
    db.flush()
    order.payment_link = build_payment_link(
        provider=payload.payment_provider,
        amount=payload.total_amount,
        currency=payload.currency,
        order_id=order.id,
        upi_vpa=payload.upi_vpa,
        merchant_name=client.name,
    )
    db.commit()
    db.refresh(order)
    return {
        "id": str(order.id),
        "payment_link": order.payment_link,
        "status": order.status,
        "total_amount": order.total_amount,
    }


@router.post("/orders/{order_id}/mark-paid")
def mark_order_paid(order_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = db.scalar(
        select(CommerceOrder).where(CommerceOrder.id == order_id, CommerceOrder.agency_id == user.agency_id)
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    order.status = "paid"
    db.commit()
    return {"id": str(order.id), "status": order.status}


# ── Ops & Self-Host Prometheus Metrics ────────────────────────────────────────


@router.get("/metrics")
def prometheus_metrics(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agents_count = db.scalar(select(func.count(Agent.id)).where(Agent.agency_id == user.agency_id)) or 0
    convs_count = db.scalar(select(func.count(Conversation.id)).where(Conversation.agency_id == user.agency_id)) or 0
    msgs_count = (
        db.scalar(
            select(func.count(Message.id))
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.agency_id == user.agency_id)
        )
        or 0
    )
    abuse_count = db.scalar(select(func.count(AbuseEvent.id)).where(AbuseEvent.agency_id == user.agency_id)) or 0

    lines = [
        "# HELP reno_agents_total Total configured AI agents for agency",
        "# TYPE reno_agents_total gauge",
        f"reno_agents_total {agents_count}",
        "# HELP reno_conversations_total Total conversations for agency",
        "# TYPE reno_conversations_total counter",
        f"reno_conversations_total {convs_count}",
        "# HELP reno_messages_total Total messages for agency",
        "# TYPE reno_messages_total counter",
        f"reno_messages_total {msgs_count}",
        "# HELP reno_abuse_events_total Total recorded abuse events",
        "# TYPE reno_abuse_events_total counter",
        f"reno_abuse_events_total {abuse_count}",
    ]
    return Response(content="\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")
