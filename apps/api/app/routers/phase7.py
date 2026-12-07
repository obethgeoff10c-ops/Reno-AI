"""Phase 7 endpoints: Client Snapshots & Bulk Rollout, Reseller Billing, Onboarding Checklist, and ROI Report."""

from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import (
    Agent, AgentQA, Booking, ClientBillingPlan, ClientSnapshot, Contact,
    Conversation, KnowledgeDocument, PhoneChannel, SocialChannel,
    UsageRecord, User, WhatsAppChannel, WhatsAppCloudChannel, WidgetChannel,
)
from ..services.audit import record_audit
from .agents import _validate_client


router = APIRouter(tags=["Phase 7"])


class SnapshotCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=1000)


class SnapshotApplyIn(BaseModel):
    target_client_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class SnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    source_client_id: uuid.UUID | None
    name: str
    description: str
    created_by: str
    created_at: datetime


class BillingPlanIn(BaseModel):
    plan_name: str = Field(default="standard", min_length=1, max_length=60)
    markup_pct: float = Field(default=30.0, ge=0.0, le=500.0)
    monthly_spend_cap_usd: float = Field(default=100.0, ge=0.0, le=1_000_000.0)


def _month_start() -> datetime:
    return datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


# --- Client Snapshots & Bulk Rollout -----------------------------------------


@router.get("/snapshots", response_model=list[SnapshotOut])
def list_snapshots(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return list(
        db.scalars(
            select(ClientSnapshot).where(ClientSnapshot.agency_id == user.agency_id).order_by(ClientSnapshot.created_at.desc())
        ).all()
    )


@router.post("/clients/{client_id}/snapshot", response_model=SnapshotOut, status_code=status.HTTP_201_CREATED)
def create_client_snapshot(
    client_id: uuid.UUID, payload: SnapshotCreateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    _validate_client(db, user, client_id)
    agents = list(
        db.scalars(select(Agent).where(Agent.client_id == client_id, Agent.deleted_at.is_(None))).all()
    )
    agent_bundles = []
    for ag in agents:
        qas = list(db.scalars(select(AgentQA).where(AgentQA.agent_id == ag.id).order_by(AgentQA.position)).all())
        agent_bundles.append({
            "name": ag.name,
            "instructions": ag.instructions,
            "personality": ag.personality,
            "brief_summary": ag.brief_summary,
            "brief_products": ag.brief_products,
            "brief_audience": ag.brief_audience,
            "brief_policies": ag.brief_policies,
            "brief_dos": ag.brief_dos,
            "brief_donts": ag.brief_donts,
            "model": ag.model,
            "provider": ag.provider,
            "prompt_language": ag.prompt_language,
            "temperature": ag.temperature,
            "max_tokens": ag.max_tokens,
            "guardrails_config": ag.guardrails_config or {},
            "qa_pairs": [{"question": q.question, "answer": q.answer} for q in qas],
        })
    snap = ClientSnapshot(
        agency_id=user.agency_id,
        source_client_id=client_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        snapshot={"agents": agent_bundles},
        created_by=user.email,
    )
    db.add(snap)
    record_audit(db, user, "snapshot.create", "client", str(client_id), {"name": snap.name, "agents": len(agent_bundles)})
    db.commit()
    db.refresh(snap)
    return snap


@router.post("/snapshots/{snapshot_id}/apply")
def apply_client_snapshot(
    snapshot_id: uuid.UUID, payload: SnapshotApplyIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    snap = db.scalar(select(ClientSnapshot).where(ClientSnapshot.id == snapshot_id, ClientSnapshot.agency_id == user.agency_id))
    if not snap:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    created_agents = 0
    for cid in payload.target_client_ids:
        _validate_client(db, user, cid)
        for bundle in (snap.snapshot or {}).get("agents") or []:
            ag = Agent(
                agency_id=user.agency_id,
                client_id=cid,
                name=bundle["name"],
                instructions=bundle.get("instructions", ""),
                personality=bundle.get("personality", ""),
                brief_summary=bundle.get("brief_summary", ""),
                brief_products=bundle.get("brief_products", ""),
                brief_audience=bundle.get("brief_audience", ""),
                brief_policies=bundle.get("brief_policies", ""),
                brief_dos=bundle.get("brief_dos", ""),
                brief_donts=bundle.get("brief_donts", ""),
                model=bundle.get("model", ""),
                provider=bundle.get("provider", "openrouter"),
                prompt_language=bundle.get("prompt_language", "es"),
                temperature=bundle.get("temperature", 0.7),
                max_tokens=bundle.get("max_tokens", 2048),
                guardrails_config=bundle.get("guardrails_config", {}),
                is_active=False,
            )
            db.add(ag)
            db.flush()
            for idx, qa in enumerate(bundle.get("qa_pairs") or []):
                db.add(AgentQA(agent_id=ag.id, position=idx, question=qa["question"], answer=qa["answer"]))
            created_agents += 1

    record_audit(
        db, user, "snapshot.apply", "snapshot", str(snap.id),
        {"target_clients": len(payload.target_client_ids), "created_agents": created_agents},
    )
    db.commit()
    return {"applied_clients": len(payload.target_client_ids), "created_agents": created_agents}


# --- Reseller Billing & Markup -----------------------------------------------


def _billing_summary(db: Session, agency_id: uuid.UUID, client_id: uuid.UUID) -> dict:
    plan = db.scalar(select(ClientBillingPlan).where(ClientBillingPlan.client_id == client_id))
    if not plan:
        plan = ClientBillingPlan(agency_id=agency_id, client_id=client_id)
        db.add(plan)
        db.flush()
    agent_ids = list(db.scalars(select(Agent.id).where(Agent.client_id == client_id)).all())
    raw_cost = 0.0
    if agent_ids:
        raw_cost = float(
            db.scalar(
                select(func.coalesce(func.sum(UsageRecord.cost_usd), 0.0)).where(
                    UsageRecord.agent_id.in_(agent_ids), UsageRecord.created_at >= _month_start()
                )
            )
            or 0.0
        )
    reseller_price = round(raw_cost * (1.0 + plan.markup_pct / 100.0), 4)
    return {
        "plan_name": plan.plan_name,
        "markup_pct": plan.markup_pct,
        "monthly_spend_cap_usd": plan.monthly_spend_cap_usd,
        "raw_cost_usd": round(raw_cost, 4),
        "reseller_price_usd": reseller_price,
        "margin_usd": round(reseller_price - raw_cost, 4),
    }


@router.get("/clients/{client_id}/billing")
def get_client_billing(client_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _validate_client(db, user, client_id)
    summary = _billing_summary(db, user.agency_id, client_id)
    db.commit()
    return summary


@router.put("/clients/{client_id}/billing")
def update_client_billing(
    client_id: uuid.UUID, payload: BillingPlanIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    _validate_client(db, user, client_id)
    plan = db.scalar(select(ClientBillingPlan).where(ClientBillingPlan.client_id == client_id))
    if not plan:
        plan = ClientBillingPlan(agency_id=user.agency_id, client_id=client_id)
        db.add(plan)
    plan.plan_name = payload.plan_name.strip()
    plan.markup_pct = payload.markup_pct
    plan.monthly_spend_cap_usd = payload.monthly_spend_cap_usd
    record_audit(db, user, "client_billing.update", "client", str(client_id), payload.model_dump())
    db.commit()
    return _billing_summary(db, user.agency_id, client_id)


# --- Client Onboarding Checklist & ROI Report --------------------------------


@router.get("/clients/{client_id}/onboarding")
def get_client_onboarding(client_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _validate_client(db, user, client_id)
    agents = list(db.scalars(select(Agent).where(Agent.client_id == client_id, Agent.deleted_at.is_(None))).all())
    agent_ids = [a.id for a in agents]
    has_agent = len(agents) > 0
    has_published = any(a.is_active for a in agents)
    has_knowledge = bool(
        agent_ids
        and (
            db.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.agent_id.in_(agent_ids)).limit(1))
            or db.scalar(select(AgentQA.id).where(AgentQA.agent_id.in_(agent_ids)).limit(1))
        )
    )
    has_channel = any(
        db.scalar(select(model.id).where(model.client_id == client_id).limit(1))
        for model in (WhatsAppChannel, WhatsAppCloudChannel, WidgetChannel, PhoneChannel, SocialChannel)
    )
    steps = [
        {"key": "create_agent", "done": has_agent},
        {"key": "add_knowledge", "done": has_knowledge},
        {"key": "connect_channel", "done": has_channel},
        {"key": "publish_agent", "done": has_published},
    ]
    completed = sum(1 for s in steps if s["done"])
    return {"completed": completed, "total": len(steps), "pct": int(completed * 100 / len(steps)), "steps": steps}


@router.get("/clients/{client_id}/roi-report")
def get_client_roi_report(client_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _validate_client(db, user, client_id)
    total_convos = int(db.scalar(select(func.count(Conversation.id)).where(Conversation.client_id == client_id)) or 0)
    resolved_convos = int(
        db.scalar(select(func.count(Conversation.id)).where(Conversation.client_id == client_id, Conversation.status == "resolved")) or 0
    )
    leads = int(db.scalar(select(func.count(Contact.id)).where(Contact.client_id == client_id)) or 0)
    bookings = int(db.scalar(select(func.count(Booking.id)).where(Booking.client_id == client_id)) or 0)
    billing = _billing_summary(db, user.agency_id, client_id)
    db.commit()
    return {
        "conversations": total_convos,
        "resolved": resolved_convos,
        "resolution_pct": round((resolved_convos * 100.0 / total_convos), 1) if total_convos else 0.0,
        "leads": leads,
        "bookings": bookings,
        **billing,
    }
