"""SaaS Subscription, Billing, Invoices, Coupons, and Signed Payment Webhooks."""

import json
import uuid
from datetime import timedelta

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import get_current_user
from ..models import AgencySubscription, BillingInvoice, SubscriptionPlan, User, now_utc
from ..services.audit import record_activity, require_rbac_role
from ..services.billing import (
    apply_verified_payment_event,
    ensure_default_plans,
    get_agency_usage_and_limits,
    record_verified_payment_webhook,
    validate_coupon,
    verify_razorpay_signature,
    verify_stripe_signature,
)

router = APIRouter(prefix="/billing", tags=["Billing"])
public_router = APIRouter(prefix="/billing", tags=["Billing Webhooks"])


@router.get("/plans")
def list_plans(db: Session = Depends(get_db)):
    plans = ensure_default_plans(db)
    return [
        {
            "id": str(p.id),
            "code": p.code,
            "name": p.name,
            "description": p.description,
            "monthly_price_cents": p.monthly_price_cents,
            "yearly_price_cents": p.yearly_price_cents,
            "currency": p.currency,
            "agent_limit": p.agent_limit,
            "message_limit": p.message_limit,
            "token_limit": p.token_limit,
            "team_limit": p.team_limit,
            "storage_mb_limit": p.storage_mb_limit,
            "integration_limit": p.integration_limit,
            "features": p.features,
        }
        for p in plans
    ]


@router.get("/subscription")
def get_subscription(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    settings = get_settings()
    info = get_agency_usage_and_limits(db, user.agency_id)
    sub: AgencySubscription = info["subscription"]
    plan: SubscriptionPlan = info["plan"]
    return {
        "subscription": {
            "id": str(sub.id),
            "plan_code": plan.code,
            "plan_name": plan.name,
            "status": sub.status,
            "billing_cycle": sub.billing_cycle,
            "provider": sub.provider,
            "trial_ends_at": sub.trial_ends_at,
            "current_period_start": sub.current_period_start,
            "current_period_end": sub.current_period_end,
            "cancel_at_period_end": sub.cancel_at_period_end,
            "coupon_code": sub.coupon_code,
            "discount_percent": sub.discount_percent,
        },
        "usage": info["usage"],
        "providers_configured": {
            "razorpay": bool(settings.razorpay_key_id and settings.razorpay_key_secret),
            "stripe": bool(settings.stripe_secret_key),
        },
    }


class CheckoutRequest(BaseModel):
    plan_code: str = Field(pattern=r"^(free|starter|professional|business|enterprise)$")
    billing_cycle: str = Field(default="monthly", pattern=r"^(monthly|yearly)$")
    provider: str = Field(default="stripe", pattern=r"^(stripe|razorpay)$")
    coupon_code: str | None = Field(default=None, max_length=64)


@router.post("/checkout")
async def initiate_checkout(payload: CheckoutRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_rbac_role(user, "admin")
    ensure_default_plans(db)
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == payload.plan_code, SubscriptionPlan.is_active.is_(True)))
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")

    sub = get_agency_usage_and_limits(db, user.agency_id)["subscription"]

    discount_percent = 0
    applied_coupon = None
    if payload.coupon_code:
        coupon = validate_coupon(db, payload.coupon_code)
        discount_percent = coupon.discount_percent
        applied_coupon = coupon.code

    base_cents = plan.yearly_price_cents if payload.billing_cycle == "yearly" else plan.monthly_price_cents
    final_cents = max(0, round(base_cents * (100 - discount_percent) / 100))

    # Free plan requires no external payment provider
    if final_cents == 0 or plan.code == "free":
        now = now_utc()
        sub.plan_id = plan.id
        sub.billing_cycle = payload.billing_cycle
        sub.status = "active"
        sub.cancel_at_period_end = False
        sub.coupon_code = applied_coupon
        sub.discount_percent = discount_percent
        sub.current_period_start = now
        sub.current_period_end = now + timedelta(days=365 if payload.billing_cycle == "yearly" else 30)
        record_activity(db, user.agency_id, user.id, "billing.plan_changed", "subscription", str(sub.id), plan.code)
        db.commit()
        return {"mode": "activated_free", "plan_code": plan.code, "status": "active"}

    settings = get_settings()
    if payload.provider == "razorpay":
        if not (settings.razorpay_key_id and settings.razorpay_key_secret):
            raise HTTPException(
                status_code=503,
                detail="Razorpay is not configured on this server. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.",
            )
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                "https://api.razorpay.com/v1/orders",
                auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
                json={
                    "amount": final_cents,
                    "currency": "INR" if plan.currency == "INR" else "USD",
                    "receipt": f"reno_{str(user.agency_id)[:8]}_{plan.code}",
                    "notes": {"agency_id": str(user.agency_id), "plan_code": plan.code, "billing_cycle": payload.billing_cycle},
                },
            )
        if resp.status_code >= 400:
            raise HTTPException(status_code=502, detail="Razorpay order creation failed")
        order = resp.json()
        inv = BillingInvoice(
            agency_id=user.agency_id,
            subscription_id=sub.id,
            provider="razorpay",
            provider_invoice_id=order.get("id"),
            amount_cents=final_cents,
            currency=order.get("currency", "USD"),
            status="pending",
            description=f"RENO AI {plan.name} ({payload.billing_cycle})",
        )
        db.add(inv)
        db.commit()
        return {
            "mode": "razorpay_order",
            "order_id": order.get("id"),
            "amount_cents": final_cents,
            "currency": order.get("currency", "USD"),
            "key_id": settings.razorpay_key_id,
        }

    # Stripe Checkout Session
    if not settings.stripe_secret_key:
        raise HTTPException(
            status_code=503,
            detail="Stripe is not configured on this server. Set STRIPE_SECRET_KEY.",
        )
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(
            "https://api.stripe.com/v1/checkout/sessions",
            headers={"Authorization": f"Bearer {settings.stripe_secret_key}"},
            data={
                "mode": "payment",
                "success_url": f"{settings.frontend_url}/billing?checkout=success",
                "cancel_url": f"{settings.frontend_url}/billing?checkout=canceled",
                "line_items[0][price_data][currency]": plan.currency.lower(),
                "line_items[0][price_data][product_data][name]": f"RENO AI {plan.name} ({payload.billing_cycle})",
                "line_items[0][price_data][unit_amount]": str(final_cents),
                "line_items[0][quantity]": "1",
                "metadata[agency_id]": str(user.agency_id),
                "metadata[plan_code]": plan.code,
                "metadata[billing_cycle]": payload.billing_cycle,
            },
        )
    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail="Stripe checkout session creation failed")
    session_obj = resp.json()
    inv = BillingInvoice(
        agency_id=user.agency_id,
        subscription_id=sub.id,
        provider="stripe",
        provider_invoice_id=session_obj.get("id"),
        amount_cents=final_cents,
        currency=plan.currency,
        status="pending",
        description=f"RENO AI {plan.name} ({payload.billing_cycle})",
        invoice_url=session_obj.get("url"),
    )
    db.add(inv)
    db.commit()
    return {"mode": "stripe_checkout", "checkout_url": session_obj.get("url"), "session_id": session_obj.get("id")}


@router.post("/cancel")
def cancel_subscription(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_rbac_role(user, "admin")
    sub = get_agency_usage_and_limits(db, user.agency_id)["subscription"]
    sub.cancel_at_period_end = True
    sub.canceled_at = now_utc()
    record_activity(db, user.agency_id, user.id, "billing.cancel_requested", "subscription", str(sub.id), "")
    db.commit()
    return {"cancel_at_period_end": True, "canceled_at": sub.canceled_at}


class CouponApply(BaseModel):
    code: str = Field(min_length=2, max_length=64)


@router.post("/apply-coupon")
def apply_coupon(payload: CouponApply, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    coupon = validate_coupon(db, payload.code)
    return {"code": coupon.code, "discount_percent": coupon.discount_percent, "valid": True}


@router.get("/invoices")
def list_invoices(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(BillingInvoice).where(BillingInvoice.agency_id == user.agency_id).order_by(BillingInvoice.created_at.desc())
    ).all()
    return [
        {
            "id": str(i.id),
            "provider": i.provider,
            "amount_cents": i.amount_cents,
            "currency": i.currency,
            "status": i.status,
            "description": i.description,
            "invoice_url": i.invoice_url,
            "paid_at": i.paid_at,
            "created_at": i.created_at,
        }
        for i in rows
    ]


@public_router.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw = await request.body()
    if not verify_razorpay_signature(raw, x_razorpay_signature, settings.razorpay_webhook_secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Razorpay signature")
    data = json.loads(raw.decode("utf-8"))
    event_id = data.get("event_id") or data.get("payload", {}).get("payment", {}).get("entity", {}).get("id") or uuid.uuid4().hex
    event_type = data.get("event", "unknown")
    _, already = record_verified_payment_webhook(db, "razorpay", str(event_id), event_type, data)
    if already:
        return {"status": "duplicate_ignored"}
    pay_entity = data.get("payload", {}).get("payment", {}).get("entity", {})
    result = apply_verified_payment_event(
        db,
        "razorpay",
        event_type,
        {
            "provider_invoice_id": pay_entity.get("order_id"),
            "provider_payment_id": pay_entity.get("id"),
            "agency_id": pay_entity.get("notes", {}).get("agency_id"),
        },
    )
    return {"status": "processed", **result}


@public_router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(default=""),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    raw = await request.body()
    if not verify_stripe_signature(raw, stripe_signature, settings.stripe_webhook_secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Stripe signature")
    data = json.loads(raw.decode("utf-8"))
    event_id = data.get("id") or uuid.uuid4().hex
    event_type = data.get("type", "unknown")
    _, already = record_verified_payment_webhook(db, "stripe", str(event_id), event_type, data)
    if already:
        return {"status": "duplicate_ignored"}
    obj = data.get("data", {}).get("object", {})
    result = apply_verified_payment_event(
        db,
        "stripe",
        event_type,
        {
            "provider_invoice_id": obj.get("id"),
            "provider_payment_id": obj.get("payment_intent"),
            "agency_id": (obj.get("metadata") or {}).get("agency_id"),
        },
    )
    return {"status": "processed", **result}
