"""Phase 9 Scale & Trust services: API keys, outbound webhooks, GDPR/DPDP privacy, abuse defense, commerce links."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import uuid
from urllib.parse import quote, urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    AbuseEvent,
    ApiKey,
    CommerceOrder,
    Contact,
    Conversation,
    Message,
    OutboundWebhook,
    WebhookDelivery,
)
from ..security import decrypt_secret, encrypt_secret


def generate_api_key() -> tuple[str, str, str]:
    """Return (plaintext_key, key_prefix, sha256_hash)."""
    raw = f"reno_live_{secrets.token_urlsafe(24)}"
    prefix = raw[:16]
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, prefix, digest


def sign_webhook_payload(secret: str, body_bytes: bytes) -> str:
    mac = hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def dispatch_webhook(
    db: Session,
    *,
    webhook: OutboundWebhook,
    event_type: str,
    payload: dict,
    timeout_seconds: float = 5.0,
) -> WebhookDelivery:
    """Send a single webhook event, sign it with HMAC-SHA256, and record WebhookDelivery."""
    body_bytes = json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8")
    secret = decrypt_secret(webhook.secret_enc) if webhook.secret_enc else ""
    headers = {"Content-Type": "application/json", "X-Reno-Event": event_type}
    if secret:
        headers["X-Reno-Signature"] = sign_webhook_payload(secret, body_bytes)

    status_code: int | None = None
    resp_text = ""
    status = "failed"

    parsed = urlparse(webhook.url)
    if parsed.scheme in ("http", "https"):
        try:
            resp = httpx.post(webhook.url, content=body_bytes, headers=headers, timeout=timeout_seconds)
            status_code = resp.status_code
            resp_text = (resp.text or "")[:1000]
            if 200 <= resp.status_code < 300:
                status = "delivered"
        except Exception as exc:
            resp_text = str(exc)[:1000]
    else:
        resp_text = "Invalid webhook URL scheme"

    delivery = WebhookDelivery(
        webhook_id=webhook.id,
        agency_id=webhook.agency_id,
        event_type=event_type,
        payload=payload,
        status_code=status_code,
        response_body=resp_text,
        status=status,
        attempts=1,
    )
    db.add(delivery)
    db.commit()
    db.refresh(delivery)
    return delivery


def export_contact_bundle(db: Session, *, agency_id: uuid.UUID, contact: Contact) -> dict:
    """Export all data held for a contact (GDPR / India DPDP right-to-access)."""
    convs = list(
        db.scalars(
            select(Conversation).where(
                Conversation.agency_id == agency_id,
                Conversation.contact_id == contact.id,
            )
        )
    )
    conv_ids = [c.id for c in convs]
    messages = (
        list(db.scalars(select(Message).where(Message.conversation_id.in_(conv_ids)).order_by(Message.created_at.asc())))
        if conv_ids
        else []
    )
    return {
        "contact": {
            "id": str(contact.id),
            "name": contact.name,
            "phone": contact.phone,
            "email": contact.email,
            "consent_status": contact.consent_status,
            "consent_source": contact.consent_source,
            "pipeline_stage": contact.pipeline_stage,
            "created_at": contact.created_at.isoformat(),
        },
        "conversations": [
            {"id": str(c.id), "channel": c.channel, "status": c.status, "created_at": c.created_at.isoformat()}
            for c in convs
        ],
        "messages": [
            {"id": str(m.id), "role": m.role, "content": m.content, "created_at": m.created_at.isoformat()}
            for m in messages
        ],
    }


def erase_contact_pii(db: Session, *, agency_id: uuid.UUID, contact: Contact) -> dict:
    """Anonymize contact PII and redact message contents (GDPR / India DPDP right-to-erasure)."""
    convs = list(
        db.scalars(
            select(Conversation).where(
                Conversation.agency_id == agency_id,
                Conversation.contact_id == contact.id,
            )
        )
    )
    conv_ids = [c.id for c in convs]
    redacted_messages = 0
    if conv_ids:
        msgs = list(db.scalars(select(Message).where(Message.conversation_id.in_(conv_ids))))
        for m in msgs:
            m.content = "[REDACTED BY PRIVACY REQUEST]"
            redacted_messages += 1

    contact.name = "Erased Contact"
    contact.phone = None
    contact.email = None
    contact.notes = ""
    contact.attributes = {}
    contact.whatsapp_contact_name = None
    db.commit()
    return {"contact_id": str(contact.id), "redacted_messages": redacted_messages, "status": "erased"}


def build_payment_link(
    *,
    provider: str,
    amount: float,
    currency: str,
    order_id: uuid.UUID,
    upi_vpa: str = "merchant@upi",
    merchant_name: str = "Reno AI Merchant",
) -> str:
    """Build a payment link for UPI, Razorpay, or Stripe."""
    amt_str = f"{amount:.2f}"
    if provider == "upi":
        return (
            f"upi://pay?pa={quote(upi_vpa)}&pn={quote(merchant_name)}"
            f"&tr={order_id}&am={amt_str}&cu={quote(currency.upper())}"
        )
    if provider == "razorpay":
        return f"https://rzp.io/i/{str(order_id)[:12]}"
    return f"https://checkout.stripe.com/pay/{order_id}"
