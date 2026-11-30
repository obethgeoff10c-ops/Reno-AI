"""Agent Templates Marketplace endpoints."""

import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, AgentTemplate, Client, TemplateReview, User

router = APIRouter(prefix="/marketplace", tags=["Marketplace"])

BUILTIN_TEMPLATES = [
    {
        "name": "B2B Sales Qualifier",
        "description": "Qualifies inbound leads using BANT criteria, answers product questions, and books discovery calls.",
        "role": "sales",
        "industry": "saas",
        "is_public": True,
        "is_featured": True,
        "tags": ["sales", "b2b", "lead-gen"],
        "config": {
            "role": "sales",
            "personality": "Consultative, concise, and goal-oriented sales specialist.",
            "brief_summary": "Qualify inbound prospects by understanding budget, authority, need, and timeline.",
            "brief_dos": "Ask one clear qualifying question at a time. Summarize value propositions clearly.",
            "brief_donts": "Never quote unapproved custom enterprise discounts.",
            "temperature": 0.5,
            "max_tokens": 1200,
        },
    },
    {
        "name": "24/7 Customer Support Tier-1",
        "description": "Resolves common support tickets from your knowledge base with source citations and escalates edge cases.",
        "role": "support",
        "industry": "ecommerce",
        "is_public": True,
        "is_featured": True,
        "tags": ["support", "rag", "helpdesk"],
        "config": {
            "role": "support",
            "personality": "Empathetic, patient, and solution-focused customer support specialist.",
            "brief_summary": "Resolve customer inquiries using verified knowledge base documentation.",
            "brief_dos": "Cite the source document when answering policy questions. Escalate billing disputes.",
            "brief_donts": "Never guess order statuses or refund policies.",
            "temperature": 0.3,
            "max_tokens": 1500,
        },
    },
    {
        "name": "HR Onboarding Concierge",
        "description": "Guides new hires through benefits, IT setup, PTO policies, and company handbook questions.",
        "role": "hr",
        "industry": "corporate",
        "is_public": True,
        "is_featured": False,
        "tags": ["hr", "onboarding", "internal"],
        "config": {
            "role": "hr",
            "personality": "Warm, organized, and welcoming People Operations assistant.",
            "brief_summary": "Help employees navigate onboarding checklists, benefits, and workplace policies.",
            "temperature": 0.4,
            "max_tokens": 1500,
        },
    },
    {
        "name": "Growth Marketing Strategist",
        "description": "Drafts campaign copy, landing page hooks, email sequences, and audience positioning.",
        "role": "marketing",
        "industry": "agency",
        "is_public": True,
        "is_featured": True,
        "tags": ["marketing", "copywriting", "campaigns"],
        "config": {
            "role": "marketing",
            "personality": "Creative, data-aware brand strategist who writes punchy, conversion-focused copy.",
            "brief_summary": "Generate multi-channel marketing campaigns aligned with brand voice.",
            "temperature": 0.8,
            "max_tokens": 2048,
        },
    },
    {
        "name": "Financial & Invoice Analyst",
        "description": "Answers billing inquiries, explains invoice line items, and summarizes expense policies.",
        "role": "finance",
        "industry": "fintech",
        "is_public": True,
        "is_featured": False,
        "tags": ["finance", "billing", "compliance"],
        "config": {
            "role": "finance",
            "personality": "Precise, transparent, and audit-conscious finance assistant.",
            "brief_summary": "Assist clients and internal teams with billing questions and financial policy guidance.",
            "temperature": 0.2,
            "max_tokens": 1500,
        },
    },
    {
        "name": "Research & Knowledge Synthesizer",
        "description": "Deep-dives into uploaded PDFs, reports, and crawled URLs to produce structured executive briefs.",
        "role": "research",
        "industry": "consulting",
        "is_public": True,
        "is_featured": True,
        "tags": ["research", "analysis", "citations"],
        "config": {
            "role": "research",
            "personality": "Analytical, thorough, and objective research analyst.",
            "brief_summary": "Synthesize complex documents and web sources into clear, cited takeaways.",
            "temperature": 0.3,
            "max_tokens": 3000,
        },
    },
]


def _ensure_seeded(db: Session) -> None:
    count = db.scalar(select(func.count(AgentTemplate.id)).where(AgentTemplate.agency_id.is_(None))) or 0
    if count > 0:
        return
    for item in BUILTIN_TEMPLATES:
        db.add(AgentTemplate(agency_id=None, **item))
    db.commit()


def _template_out(db: Session, tpl: AgentTemplate) -> dict:
    avg_rating = db.scalar(select(func.avg(TemplateReview.rating)).where(TemplateReview.template_id == tpl.id))
    review_count = db.scalar(select(func.count(TemplateReview.id)).where(TemplateReview.template_id == tpl.id)) or 0
    return {
        "id": str(tpl.id),
        "agency_id": str(tpl.agency_id) if tpl.agency_id else None,
        "is_builtin": tpl.agency_id is None,
        "name": tpl.name,
        "description": tpl.description,
        "role": tpl.role,
        "industry": tpl.industry,
        "avatar_url": tpl.avatar_url,
        "config": tpl.config,
        "is_public": tpl.is_public,
        "is_featured": tpl.is_featured,
        "use_count": tpl.use_count,
        "tags": tpl.tags or [],
        "avg_rating": round(float(avg_rating), 2) if avg_rating is not None else None,
        "review_count": int(review_count),
        "created_at": tpl.created_at,
    }


@router.get("/templates")
def list_templates(
    role: str | None = Query(default=None),
    industry: str | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _ensure_seeded(db)
    stmt = select(AgentTemplate).where(
        or_(
            AgentTemplate.agency_id.is_(None),
            AgentTemplate.agency_id == user.agency_id,
            AgentTemplate.is_public.is_(True),
        )
    )
    if role:
        stmt = stmt.where(AgentTemplate.role == role)
    if industry:
        stmt = stmt.where(AgentTemplate.industry == industry)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(AgentTemplate.name.ilike(like), AgentTemplate.description.ilike(like)))
    rows = db.scalars(stmt.order_by(AgentTemplate.is_featured.desc(), AgentTemplate.use_count.desc())).all()
    return [_template_out(db, r) for r in rows]


class TemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    description: str = ""
    role: str = Field(default="custom", max_length=60)
    industry: str = Field(default="", max_length=160)
    is_public: bool = False
    tags: list[str] = []
    source_agent_id: uuid.UUID | None = None
    config: dict | None = None


@router.post("/templates", status_code=status.HTTP_201_CREATED)
def create_template(
    payload: TemplateCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    config = dict(payload.config or {})
    if payload.source_agent_id:
        agent = db.scalar(
            select(Agent).where(
                Agent.id == payload.source_agent_id,
                Agent.agency_id == user.agency_id,
                Agent.deleted_at.is_(None),
            )
        )
        if not agent:
            raise HTTPException(status_code=404, detail="Source agent not found")
        config = {
            "role": agent.role or payload.role,
            "personality": agent.personality,
            "instructions": agent.instructions,
            "brief_summary": agent.brief_summary,
            "brief_products": agent.brief_products,
            "brief_audience": agent.brief_audience,
            "brief_policies": agent.brief_policies,
            "brief_dos": agent.brief_dos,
            "brief_donts": agent.brief_donts,
            "temperature": agent.temperature,
            "max_tokens": agent.max_tokens,
            "workflow_graph": agent.workflow_graph,
        }
    tpl = AgentTemplate(
        agency_id=user.agency_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        role=payload.role.strip(),
        industry=payload.industry.strip(),
        config=config,
        is_public=payload.is_public,
        tags=payload.tags,
    )
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return _template_out(db, tpl)


class InstallTemplateRequest(BaseModel):
    client_id: uuid.UUID
    name: str | None = Field(default=None, max_length=180)


@router.post("/templates/{template_id}/install", status_code=status.HTTP_201_CREATED)
def install_template(
    template_id: uuid.UUID,
    payload: InstallTemplateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tpl = db.scalar(
        select(AgentTemplate).where(
            AgentTemplate.id == template_id,
            or_(
                AgentTemplate.agency_id.is_(None),
                AgentTemplate.agency_id == user.agency_id,
                AgentTemplate.is_public.is_(True),
            ),
        )
    )
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    client = db.scalar(select(Client).where(Client.id == payload.client_id, Client.agency_id == user.agency_id))
    if not client:
        raise HTTPException(status_code=400, detail="The selected client does not exist")
    cfg = tpl.config or {}
    allowed = {
        "role", "personality", "instructions", "brief_summary", "brief_products",
        "brief_audience", "brief_policies", "brief_dos", "brief_donts",
        "temperature", "max_tokens", "workflow_graph",
    }
    agent_kwargs = {k: v for k, v in cfg.items() if k in allowed}
    agent = Agent(
        agency_id=user.agency_id,
        client_id=client.id,
        name=(payload.name.strip() if payload.name else "") or tpl.name,
        description=tpl.description,
        tags=tpl.tags or [],
        status="draft",
        is_active=False,
        **agent_kwargs,
    )
    db.add(agent)
    tpl.use_count = (tpl.use_count or 0) + 1
    db.commit()
    db.refresh(agent)
    return {"agent_id": str(agent.id), "name": agent.name}


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=2000)


@router.post("/templates/{template_id}/reviews", status_code=status.HTTP_201_CREATED)
def add_review(
    template_id: uuid.UUID,
    payload: ReviewCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tpl = db.scalar(select(AgentTemplate).where(AgentTemplate.id == template_id))
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    review = TemplateReview(
        template_id=tpl.id,
        agency_id=user.agency_id,
        rating=payload.rating,
        comment=payload.comment.strip(),
    )
    db.add(review)
    db.commit()
    return _template_out(db, tpl)


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(
    template_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    tpl = db.scalar(
        select(AgentTemplate).where(AgentTemplate.id == template_id, AgentTemplate.agency_id == user.agency_id)
    )
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    db.delete(tpl)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
