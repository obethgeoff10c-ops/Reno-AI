"""SaaS Subscription, Quota Enforcement, and Verified Payment Provider Service."""

import hashlib
import hmac
import time
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (
    AgencySubscription,
    Agent,
    BillingInvoice,
    BusinessIntegration,
    Conversation,
    Coupon,
    KnowledgeDocument,
    Message,
    PaymentWebhookEvent,
    SubscriptionPlan,
    UsageRecord,
    User,
    now_utc,
)

DEFAULT_PLANS = [
    {
        "code": "free",
        "name": "Free",
        "description": "Explore RENO AI with core agent building and sandbox testing.",
        "monthly_price_cents": 0,
        "yearly_price_cents": 0,
        "currency": "USD",
        "agent_limit": 2,
        "message_limit": 500,
        "token_limit": 100_000,
        "team_limit": 1,
        "storage_mb_limit": 50,
        "integration_limit": 1,
        "sort_order": 0,
        "features": {"custom_branding": False, "sso_mfa": True, "api_access": False, "priority_support": False},
    },
    {
        "code": "starter",
        "name": "Starter",
        "description": "For small businesses automating customer support and lead capture.",
        "monthly_price_cents": 2900,
        "yearly_price_cents": 29000,
        "currency": "USD",
        "agent_limit": 5,
        "message_limit": 5_000,
        "token_limit": 1_000_000,
        "team_limit": 3,
        "storage_mb_limit": 500,
        "integration_limit": 5,
        "sort_order": 1,
        "features": {"custom_branding": False, "sso_mfa": True, "api_access": True, "priority_support": False},
    },
    {
        "code": "professional",
        "name": "Professional",
        "description": "For growing teams needing multi-channel automation and analytics.",
        "monthly_price_cents": 7900,
        "yearly_price_cents": 79000,
        "currency": "USD",
        "agent_limit": 20,
        "message_limit": 25_000,
        "token_limit": 5_000_000,
        "team_limit": 10,
        "storage_mb_limit": 2048,
        "integration_limit": 15,
        "sort_order": 2,
        "features": {"custom_branding": True, "sso_mfa": True, "api_access": True, "priority_support": True},
    },
    {
        "code": "business",
        "name": "Business",
        "description": "For agencies managing multiple client workspaces and high volume.",
        "monthly_price_cents": 19900,
        "yearly_price_cents": 199000,
        "currency": "USD",
        "agent_limit": 75,
        "message_limit": 150_000,
        "token_limit": 25_000_000,
        "team_limit": 35,
        "storage_mb_limit": 10240,
        "integration_limit": 50,
        "sort_order": 3,
        "features": {"custom_branding": True, "sso_mfa": True, "api_access": True, "priority_support": True},
    },
    {
        "code": "enterprise",
        "name": "Enterprise",
        "description": "Custom scale, dedicated SLA, unlimited workspaces, and compliance controls.",
        "monthly_price_cents": 49900,
        "yearly_price_cents": 499000,
        "currency": "USD",
        "agent_limit": 1000,
        "message_limit": 2_000_000,
        "token_limit": 250_000_000,
        "team_limit": 500,
        "storage_mb_limit": 102400,
        "integration_limit": 500,
        "sort_order": 4,
        "features": {"custom_branding": True, "sso_mfa": True, "api_access": True, "priority_support": True, "dedicated_sla": True},
    },
]


def ensure_default_plans(db: Session) -> list[SubscriptionPlan]:
    existing = {p.code: p for p in db.scalars(select(SubscriptionPlan)).all()}
    created = False
    for spec in DEFAULT_PLANS:
        if spec["code"] not in existing:
            db.add(SubscriptionPlan(**spec))
            created = True
    if created:
        db.commit()
    return list(db.scalars(select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True)).order_by(SubscriptionPlan.sort_order)).all())


def get_or_create_subscription(db: Session, agency_id: uuid.UUID) -> AgencySubscription:
    sub = db.scalar(select(AgencySubscription).where(AgencySubscription.agency_id == agency_id))
    if sub:
        return sub
    plans = ensure_default_plans(db)
    free_plan = next((p for p in plans if p.code == "free"), plans[0])
    now = now_utc()
    sub = AgencySubscription(
        agency_id=agency_id,
        plan_id=free_plan.id,
        status="active",
        billing_cycle="monthly",
        provider="none",
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


def get_agency_usage_and_limits(db: Session, agency_id: uuid.UUID) -> dict:
    sub = get_or_create_subscription(db, agency_id)
    plan = db.get(SubscriptionPlan, sub.plan_id)

    period_start = sub.current_period_start or (now_utc() - timedelta(days=30))
    agents_count = db.scalar(select(func.count(Agent.id)).where(Agent.agency_id == agency_id, Agent.deleted_at.is_(None))) or 0
    messages_count = db.scalar(
        select(func.count(Message.id))
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Conversation.agency_id == agency_id, Message.created_at >= period_start)
    ) or 0
    tokens_used = db.scalar(
        select(func.coalesce(func.sum(UsageRecord.total_tokens), 0))
        .where(UsageRecord.agency_id == agency_id, UsageRecord.created_at >= period_start)
    ) or 0
    team_count = db.scalar(select(func.count(User.id)).where(User.agency_id == agency_id)) or 0
    integrations_count = db.scalar(
        select(func.count(BusinessIntegration.id)).where(BusinessIntegration.agency_id == agency_id)
    ) or 0
    storage_bytes = db.scalar(
        select(func.coalesce(func.sum(KnowledgeDocument.file_size), 0))
        .join(Agent, KnowledgeDocument.agent_id == Agent.id)
        .where(Agent.agency_id == agency_id)
    ) or 0
    storage_mb = round(float(storage_bytes) / (1024 * 1024), 2)

    return {
        "subscription": sub,
        "plan": plan,
        "usage": {
            "agents": {"used": int(agents_count), "limit": plan.agent_limit},
            "messages": {"used": int(messages_count), "limit": plan.message_limit},
            "tokens": {"used": int(tokens_used), "limit": plan.token_limit},
            "team_members": {"used": int(team_count), "limit": plan.team_limit},
            "storage_mb": {"used": storage_mb, "limit": plan.storage_mb_limit},
            "integrations": {"used": int(integrations_count), "limit": plan.integration_limit},
        },
    }


def check_quota(db: Session, agency_id: uuid.UUID, resource: str) -> None:
    """Enforce subscription quota for a resource ('agents', 'messages', 'team_members', 'integrations')."""
    info = get_agency_usage_and_limits(db, agency_id)
    sub: AgencySubscription = info["subscription"]
    if sub.status in ("canceled", "past_due"):
        raise HTTPException(status_code=402, detail="Subscription is inactive. Please update billing to continue.")
    metric = info["usage"].get(resource)
    if metric and metric["used"] >= metric["limit"]:
        raise HTTPException(
            status_code=402,
            detail=f"Plan limit reached for {resource.replace('_', ' ')} ({metric['used']}/{metric['limit']}). Upgrade your plan.",
        )


def verify_razorpay_signature(raw_body: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def verify_stripe_signature(raw_body: bytes, sig_header: str, secret: str, tolerance_seconds: int = 300) -> bool:
    if not secret or not sig_header:
        return False
    parts: dict[str, str] = {}
    for item in sig_header.split(","):
        if "=" in item:
            k, v = item.split("=", 1)
            parts[k.strip()] = v.strip()
    ts = parts.get("t")
    v1 = parts.get("v1")
    if not ts or not v1:
        return False
    try:
        if abs(int(time.time()) - int(ts)) > tolerance_seconds:
            return False
    except ValueError:
        return False
    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, v1)


def record_verified_payment_webhook(
    db: Session,
    provider: str,
    event_id: str,
    event_type: str,
    payload: dict,
) -> tuple[PaymentWebhookEvent, bool]:
    """Idempotently store a verified webhook event. Returns (event, already_processed)."""
    existing = db.scalar(
        select(PaymentWebhookEvent).where(
            PaymentWebhookEvent.provider == provider,
            PaymentWebhookEvent.event_id == event_id,
        )
    )
    if existing:
        return existing, True
    ev = PaymentWebhookEvent(provider=provider, event_id=event_id, event_type=event_type, payload=payload)
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev, False


def apply_verified_payment_event(db: Session, provider: str, event_type: str, payload: dict) -> dict:
    """Apply verified payment state transitions for Razorpay or Stripe."""
    settings = get_settings()
    if provider == "razorpay" and not settings.razorpay_webhook_secret:
        raise HTTPException(status_code=503, detail="Razorpay webhook secret not configured")
    if provider == "stripe" and not settings.stripe_webhook_secret:
        raise HTTPException(status_code=503, detail="Stripe webhook secret not configured")

    invoice_id = payload.get("provider_invoice_id")
    payment_id = payload.get("provider_payment_id")
    agency_id_raw = payload.get("agency_id")

    if invoice_id:
        inv = db.scalar(select(BillingInvoice).where(BillingInvoice.provider_invoice_id == invoice_id))
        if inv and event_type in ("payment.captured", "invoice.paid", "checkout.session.completed"):
            inv.status = "paid"
            inv.provider_payment_id = payment_id or inv.provider_payment_id
            inv.paid_at = now_utc()
            if inv.subscription_id:
                sub = db.get(AgencySubscription, inv.subscription_id)
                if sub:
                    sub.status = "active"
                    days = 365 if sub.billing_cycle == "yearly" else 30
                    sub.current_period_start = now_utc()
                    sub.current_period_end = now_utc() + timedelta(days=days)
            db.commit()
            return {"updated": True, "invoice_id": str(inv.id)}

    if agency_id_raw:
        try:
            aid = uuid.UUID(str(agency_id_raw))
            sub = db.scalar(select(AgencySubscription).where(AgencySubscription.agency_id == aid))
            if sub and event_type in ("subscription.cancelled", "customer.subscription.deleted"):
                sub.status = "canceled"
                sub.canceled_at = now_utc()
                db.commit()
                return {"updated": True, "subscription_status": "canceled"}
        except ValueError:
            pass
    return {"updated": False}


def validate_coupon(db: Session, code: str) -> Coupon:
    coupon = db.scalar(select(Coupon).where(Coupon.code == code.strip().upper(), Coupon.is_active.is_(True)))
    if not coupon:
        raise HTTPException(status_code=404, detail="Coupon code is invalid or inactive")
    if coupon.valid_until and coupon.valid_until < now_utc():
        raise HTTPException(status_code=400, detail="Coupon has expired")
    if coupon.max_redemptions is not None and coupon.redemptions >= coupon.max_redemptions:
        raise HTTPException(status_code=400, detail="Coupon redemption limit reached")
    return coupon
