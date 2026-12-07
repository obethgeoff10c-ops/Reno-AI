"""Phase 4 endpoints: Agent Template Marketplace, Self-Improvement Feedback Loop, and Billing Quotas."""

from datetime import datetime
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, AgentFeedback, AgentQA, User
from ..schemas import AgentOut
from ..services.audit import record_audit
from ..services.quotas import get_or_create_quota, get_quota_status
from .agents import _agent, _validate_client


router = APIRouter(tags=["Phase 4"])


_MARKETPLACE_TEMPLATES = [
    {
        "id": "support-pro",
        "name": "Customer Support Specialist",
        "category": "Support",
        "description": "Resolves product questions from knowledge docs, cites sources, and escalates billing/account issues.",
        "instructions": "Answer customer questions clearly using only verified knowledge base documents. Cite the source document when applicable. Escalate billing disputes or account security requests to a human agent.",
        "personality": "Empathetic, concise, and solution-oriented.",
        "qa_pairs": [
            {"question": "How do I reset my password?", "answer": "You can reset your password from the login screen by clicking 'Forgot password'."},
        ],
    },
    {
        "id": "sales-sdr",
        "name": "Inbound Sales & Qualification",
        "category": "Sales",
        "description": "Qualifies inbound leads, captures contact details, answers pricing questions, and books demos.",
        "instructions": "Greet prospects warmly, understand their use case and team size, answer product questions, and capture their name and email before offering to schedule a demo.",
        "personality": "Consultative, upbeat, and clear without being pushy.",
        "qa_pairs": [
            {"question": "Do you offer custom enterprise plans?", "answer": "Yes, we offer custom enterprise plans with dedicated support and SLAs. Share your email and team size so our team can prepare a quote."},
        ],
    },
    {
        "id": "ops-triage",
        "name": "Operations & Incident Triage",
        "category": "Ops",
        "description": "Collects incident details, checks runbooks, and routes urgent issues with structured summaries.",
        "instructions": "Gather affected service, severity, and reproduction steps. Check runbooks first and summarize findings before escalating.",
        "personality": "Calm, structured, and precise.",
        "qa_pairs": [],
    },
    {
        "id": "hr-people",
        "name": "HR & People Ops Assistant",
        "category": "HR",
        "description": "Answers employee policy, PTO, and onboarding questions from internal handbooks.",
        "instructions": "Help employees find answers in company HR policies. Never invent benefits or leave rules; escalate personal HR cases to People Ops.",
        "personality": "Warm, supportive, and confidential.",
        "qa_pairs": [],
    },
    {
        "id": "logistics-tracker",
        "name": "Logistics & Order Tracking",
        "category": "Logistics",
        "description": "Handles shipment status inquiries, delivery windows, and return/exchange requests.",
        "instructions": "Ask for the order number when checking shipment status. Explain return windows clearly and escalate damaged-shipment claims.",
        "personality": "Helpful, fast, and reassuring.",
        "qa_pairs": [],
    },
]


class TemplateInstallIn(BaseModel):
    client_id: uuid.UUID
    name: str | None = Field(default=None, min_length=1, max_length=180)


class FeedbackIn(BaseModel):
    rating: Literal["up", "down"]
    comment: str = Field(default="", max_length=2000)
    suggested_question: str = Field(default="", max_length=500)
    suggested_answer: str = Field(default="", max_length=4000)
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    agent_id: uuid.UUID
    rating: str
    comment: str
    suggested_question: str
    suggested_answer: str
    status: str
    created_at: datetime


class QuotaUpdateIn(BaseModel):
    plan_name: Literal["starter", "pro", "enterprise"] = "starter"
    monthly_token_limit: int = Field(default=1_000_000, ge=0, le=1_000_000_000)
    monthly_cost_limit_usd: float = Field(default=50.0, ge=0.0, le=1_000_000.0)
    enforce_limit: bool = False


# --- Marketplace -------------------------------------------------------------


@router.get("/marketplace/templates")
def list_marketplace_templates(user: User = Depends(get_current_user)):
    return _MARKETPLACE_TEMPLATES


@router.post("/marketplace/templates/{template_id}/install", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
def install_marketplace_template(
    template_id: str,
    payload: TemplateInstallIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _validate_client(db, user, payload.client_id)
    tpl = next((t for t in _MARKETPLACE_TEMPLATES if t["id"] == template_id), None)
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    agent = Agent(
        agency_id=user.agency_id,
        client_id=payload.client_id,
        name=(payload.name or tpl["name"]).strip(),
        instructions=tpl["instructions"],
        personality=tpl["personality"],
        prompt_language="en",
        guardrails_config={"prompt_injection_defense": True, "pii_redaction": False, "blocked_topics": [], "refusal_message": "", "max_output_chars": 0},
        is_active=False,
    )
    db.add(agent)
    db.flush()
    for idx, qa in enumerate(tpl.get("qa_pairs") or []):
        db.add(AgentQA(agent_id=agent.id, position=idx, question=qa["question"], answer=qa["answer"]))
    record_audit(db, user, "marketplace.install", "agent", str(agent.id), {"template_id": template_id})
    db.commit()
    return _agent(db, user, agent.id)


# --- Self-Improvement Feedback Loop ------------------------------------------


@router.get("/agents/{agent_id}/feedback", response_model=list[FeedbackOut])
def list_feedback(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    return list(
        db.scalars(
            select(AgentFeedback).where(AgentFeedback.agent_id == agent.id).order_by(AgentFeedback.created_at.desc()).limit(50)
        ).all()
    )


@router.post("/agents/{agent_id}/feedback", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    agent_id: uuid.UUID, payload: FeedbackIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    entry = AgentFeedback(
        agency_id=user.agency_id,
        agent_id=agent.id,
        conversation_id=payload.conversation_id,
        message_id=payload.message_id,
        rating=payload.rating,
        comment=payload.comment.strip(),
        suggested_question=payload.suggested_question.strip(),
        suggested_answer=payload.suggested_answer.strip(),
        status="pending",
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.post("/agents/{agent_id}/feedback/{feedback_id}/apply", response_model=FeedbackOut)
def apply_feedback_fix(
    agent_id: uuid.UUID, feedback_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    """Human-approved self-improvement: promote suggested Q&A into the agent's knowledge."""
    agent = _agent(db, user, agent_id)
    entry = db.scalar(select(AgentFeedback).where(AgentFeedback.id == feedback_id, AgentFeedback.agent_id == agent.id))
    if not entry:
        raise HTTPException(status_code=404, detail="Feedback not found")
    if entry.suggested_question.strip() and entry.suggested_answer.strip():
        db.add(AgentQA(agent_id=agent.id, question=entry.suggested_question.strip(), answer=entry.suggested_answer.strip()))
    entry.status = "applied"
    record_audit(db, user, "feedback.apply", "agent", str(agent.id), {"feedback_id": str(entry.id)})
    db.commit()
    db.refresh(entry)
    return entry


@router.post("/agents/{agent_id}/feedback/{feedback_id}/dismiss", response_model=FeedbackOut)
def dismiss_feedback(
    agent_id: uuid.UUID, feedback_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    entry = db.scalar(select(AgentFeedback).where(AgentFeedback.id == feedback_id, AgentFeedback.agent_id == agent.id))
    if not entry:
        raise HTTPException(status_code=404, detail="Feedback not found")
    entry.status = "dismissed"
    db.commit()
    db.refresh(entry)
    return entry


# --- Billing & Quotas --------------------------------------------------------


@router.get("/billing/quota")
def get_billing_quota(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return get_quota_status(db, user.agency_id)


@router.put("/billing/quota")
def update_billing_quota(payload: QuotaUpdateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    quota = get_or_create_quota(db, user.agency_id)
    quota.plan_name = payload.plan_name
    quota.monthly_token_limit = payload.monthly_token_limit
    quota.monthly_cost_limit_usd = payload.monthly_cost_limit_usd
    quota.enforce_limit = payload.enforce_limit
    record_audit(db, user, "billing.quota_update", "agency", str(user.agency_id), payload.model_dump())
    db.commit()
    return get_quota_status(db, user.agency_id)
