"""Super-Admin Control Center Router (strictly gated by require_super_admin)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_super_admin
from ..models import (
    Agency,
    AgencySubscription,
    Agent,
    BillingInvoice,
    BusinessIntegration,
    Conversation,
    Coupon,
    ErrorLog,
    FeatureFlag,
    PlatformAnnouncement,
    PlatformAuditLog,
    SubscriptionPlan,
    SupportTicket,
    SupportTicketMessage,
    UsageRecord,
    User,
    WorkflowRun,
    now_utc,
)
from ..services.billing import ensure_default_plans

router = APIRouter(prefix="/admin", tags=["Super Admin"])


def _audit(db: Session, actor: User, action: str, target_type: str, target_id: str, details: dict | None = None) -> None:
    db.add(
        PlatformAuditLog(
            actor_user_id=actor.id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details or {},
        )
    )


@router.get("/overview")
def admin_overview(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    orgs = db.scalar(select(func.count(Agency.id))) or 0
    suspended_orgs = db.scalar(select(func.count(Agency.id)).where(Agency.status == "suspended")) or 0
    users = db.scalar(select(func.count(User.id))) or 0
    agents = db.scalar(select(func.count(Agent.id)).where(Agent.deleted_at.is_(None))) or 0
    conversations = db.scalar(select(func.count(Conversation.id))) or 0
    open_tickets = db.scalar(select(func.count(SupportTicket.id)).where(SupportTicket.status.in_(["open", "in_progress"]))) or 0
    tokens = db.scalar(select(func.coalesce(func.sum(UsageRecord.total_tokens), 0))) or 0
    revenue_cents = db.scalar(
        select(func.coalesce(func.sum(BillingInvoice.amount_cents), 0)).where(BillingInvoice.status == "paid")
    ) or 0
    failed_jobs = db.scalar(select(func.count(WorkflowRun.id)).where(WorkflowRun.status == "failed")) or 0
    errors_count = db.scalar(select(func.count(ErrorLog.id))) or 0

    return {
        "organizations": orgs,
        "suspended_organizations": suspended_orgs,
        "users": users,
        "agents": agents,
        "conversations": conversations,
        "open_tickets": open_tickets,
        "total_tokens": int(tokens),
        "revenue_cents": int(revenue_cents),
        "failed_jobs": failed_jobs,
        "errors_count": errors_count,
    }


@router.get("/organizations")
def list_organizations(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    agencies = db.scalars(select(Agency).order_by(Agency.created_at.desc())).all()
    subs = {s.agency_id: s for s in db.scalars(select(AgencySubscription)).all()}
    plans = {p.id: p for p in db.scalars(select(SubscriptionPlan)).all()}
    result = []
    for a in agencies:
        sub = subs.get(a.id)
        plan = plans.get(sub.plan_id) if sub else None
        user_cnt = db.scalar(select(func.count(User.id)).where(User.agency_id == a.id)) or 0
        agent_cnt = db.scalar(select(func.count(Agent.id)).where(Agent.agency_id == a.id, Agent.deleted_at.is_(None))) or 0
        result.append({
            "id": str(a.id),
            "name": a.name,
            "slug": a.slug,
            "status": a.status,
            "suspended_reason": a.suspended_reason,
            "plan_name": plan.name if plan else "Free",
            "subscription_status": sub.status if sub else "active",
            "users_count": user_cnt,
            "agents_count": agent_cnt,
            "created_at": a.created_at,
        })
    return result


class OrgStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(active|suspended)$")
    reason: str = Field(default="", max_length=500)


@router.patch("/organizations/{agency_id}/status")
def update_organization_status(
    agency_id: uuid.UUID,
    payload: OrgStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    agency = db.get(Agency, agency_id)
    if not agency:
        raise HTTPException(status_code=404, detail="Organization not found")
    if agency.id == admin.agency_id and payload.status == "suspended":
        raise HTTPException(status_code=400, detail="Cannot suspend your own super-admin organization")
    agency.status = payload.status
    agency.suspended_reason = payload.reason.strip() if payload.status == "suspended" else None
    agency.suspended_at = now_utc() if payload.status == "suspended" else None
    _audit(db, admin, f"org.{payload.status}", "agency", str(agency.id), {"reason": payload.reason})
    db.commit()
    return {"id": str(agency.id), "status": agency.status}


@router.get("/plans")
def admin_list_plans(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    plans = ensure_default_plans(db)
    return [
        {
            "id": str(p.id),
            "code": p.code,
            "name": p.name,
            "monthly_price_cents": p.monthly_price_cents,
            "yearly_price_cents": p.yearly_price_cents,
            "agent_limit": p.agent_limit,
            "message_limit": p.message_limit,
            "token_limit": p.token_limit,
            "team_limit": p.team_limit,
            "is_active": p.is_active,
        }
        for p in plans
    ]


class PlanUpdate(BaseModel):
    monthly_price_cents: int | None = Field(default=None, ge=0)
    yearly_price_cents: int | None = Field(default=None, ge=0)
    agent_limit: int | None = Field(default=None, ge=1)
    message_limit: int | None = Field(default=None, ge=1)
    token_limit: int | None = Field(default=None, ge=1000)
    team_limit: int | None = Field(default=None, ge=1)


@router.patch("/plans/{plan_id}")
def admin_update_plan(
    plan_id: uuid.UUID,
    payload: PlanUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    plan = db.get(SubscriptionPlan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(plan, field, val)
    _audit(db, admin, "plan.updated", "plan", plan.code, payload.model_dump(exclude_none=True))
    db.commit()
    return {"id": str(plan.id), "code": plan.code}


class CouponCreate(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    discount_percent: int = Field(ge=1, le=100)
    max_redemptions: int | None = Field(default=None, ge=1)


@router.get("/coupons")
def admin_list_coupons(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    rows = db.scalars(select(Coupon).order_by(Coupon.created_at.desc())).all()
    return [
        {"id": str(c.id), "code": c.code, "discount_percent": c.discount_percent, "redemptions": c.redemptions, "max_redemptions": c.max_redemptions, "is_active": c.is_active}
        for c in rows
    ]


@router.post("/coupons", status_code=status.HTTP_201_CREATED)
def admin_create_coupon(payload: CouponCreate, db: Session = Depends(get_db), admin: User = Depends(require_super_admin)):
    code = payload.code.strip().upper()
    if db.scalar(select(Coupon).where(Coupon.code == code)):
        raise HTTPException(status_code=409, detail="Coupon code already exists")
    c = Coupon(code=code, discount_percent=payload.discount_percent, max_redemptions=payload.max_redemptions)
    db.add(c)
    _audit(db, admin, "coupon.created", "coupon", code, {"discount_percent": payload.discount_percent})
    db.commit()
    db.refresh(c)
    return {"id": str(c.id), "code": c.code, "discount_percent": c.discount_percent}


@router.get("/feature-flags")
def admin_list_flags(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    rows = db.scalars(select(FeatureFlag).order_by(FeatureFlag.key)).all()
    return [
        {"id": str(f.id), "key": f.key, "name": f.name, "description": f.description, "enabled": f.enabled, "rollout_percent": f.rollout_percent}
        for f in rows
    ]


class FlagUpsert(BaseModel):
    key: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=500)
    enabled: bool = True
    rollout_percent: int = Field(default=100, ge=0, le=100)


@router.post("/feature-flags")
def admin_upsert_flag(payload: FlagUpsert, db: Session = Depends(get_db), admin: User = Depends(require_super_admin)):
    flag = db.scalar(select(FeatureFlag).where(FeatureFlag.key == payload.key.strip()))
    if flag:
        flag.name = payload.name.strip()
        flag.description = payload.description.strip()
        flag.enabled = payload.enabled
        flag.rollout_percent = payload.rollout_percent
    else:
        flag = FeatureFlag(**payload.model_dump())
        db.add(flag)
    _audit(db, admin, "feature_flag.updated", "feature_flag", payload.key, {"enabled": payload.enabled})
    db.commit()
    db.refresh(flag)
    return {"id": str(flag.id), "key": flag.key, "enabled": flag.enabled}


@router.get("/announcements/active")
def public_active_announcements(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.scalars(
        select(PlatformAnnouncement).where(PlatformAnnouncement.is_active.is_(True)).order_by(PlatformAnnouncement.created_at.desc()).limit(5)
    ).all()
    return [
        {"id": str(a.id), "title": a.title, "body": a.body, "severity": a.severity, "created_at": a.created_at}
        for a in rows
    ]


class AnnouncementCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=2, max_length=2000)
    severity: str = Field(default="info", pattern=r"^(info|warning|critical)$")


@router.post("/announcements", status_code=status.HTTP_201_CREATED)
def admin_create_announcement(
    payload: AnnouncementCreate, db: Session = Depends(get_db), admin: User = Depends(require_super_admin)
):
    a = PlatformAnnouncement(title=payload.title.strip(), body=payload.body.strip(), severity=payload.severity)
    db.add(a)
    _audit(db, admin, "announcement.created", "announcement", payload.title, {"severity": payload.severity})
    db.commit()
    db.refresh(a)
    return {"id": str(a.id), "title": a.title, "severity": a.severity}


@router.get("/support/tickets")
def admin_list_tickets(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    rows = db.scalars(select(SupportTicket).order_by(SupportTicket.updated_at.desc()).limit(100)).all()
    return [
        {
            "id": str(t.id),
            "agency_id": str(t.agency_id),
            "subject": t.subject,
            "category": t.category,
            "priority": t.priority,
            "status": t.status,
            "created_at": t.created_at,
        }
        for t in rows
    ]


class AdminTicketUpdate(BaseModel):
    status: str | None = Field(default=None, pattern=r"^(open|in_progress|waiting_on_customer|resolved|closed)$")
    reply: str | None = Field(default=None, max_length=4000)


@router.patch("/support/tickets/{ticket_id}")
def admin_update_ticket(
    ticket_id: uuid.UUID,
    payload: AdminTicketUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_super_admin),
):
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if payload.status:
        ticket.status = payload.status
    if payload.reply and payload.reply.strip():
        db.add(SupportTicketMessage(ticket_id=ticket.id, sender_id=admin.id, is_staff=True, body=payload.reply.strip()))
    ticket.updated_at = now_utc()
    _audit(db, admin, "support_ticket.updated", "support_ticket", str(ticket.id), {"status": ticket.status})
    db.commit()
    return {"id": str(ticket.id), "status": ticket.status}


@router.get("/integration-health")
def admin_integration_health(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    rows = db.execute(
        select(BusinessIntegration.provider, BusinessIntegration.status, func.count(BusinessIntegration.id))
        .group_by(BusinessIntegration.provider, BusinessIntegration.status)
    ).all()
    return [{"provider": p, "status": s, "count": int(c)} for p, s, c in rows]


@router.get("/error-logs")
def admin_error_logs(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    rows = db.scalars(select(ErrorLog).order_by(ErrorLog.created_at.desc()).limit(100)).all()
    return [
        {
            "id": str(e.id),
            "source": e.source,
            "path": e.path,
            "error_type": e.error_type,
            "message": e.message,
            "created_at": e.created_at,
        }
        for e in rows
    ]


@router.get("/audit-logs")
def admin_audit_logs(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    rows = db.scalars(select(PlatformAuditLog).order_by(PlatformAuditLog.created_at.desc()).limit(100)).all()
    return [
        {
            "id": str(l.id),
            "action": l.action,
            "target_type": l.target_type,
            "target_id": l.target_id,
            "details": l.details,
            "created_at": l.created_at,
        }
        for l in rows
    ]
