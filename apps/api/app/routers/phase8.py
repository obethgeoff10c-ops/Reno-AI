"""Phase 8 Intelligence router: conversation insights, knowledge gaps, URL freshness, A/B simulation, and cost control."""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import (
    Agent,
    AgentQA,
    AgentSimulation,
    Conversation,
    ConversationInsight,
    CostPolicy,
    KnowledgeDocument,
    KnowledgeGap,
    User,
)
from ..services.intelligence import (
    analyze_conversation,
    check_url_freshness,
    evaluate_cost_policy,
    record_knowledge_gap,
    run_ab_simulation,
)

router = APIRouter(prefix="/phase8", tags=["phase8"])


class KnowledgeGapCreate(BaseModel):
    client_id: uuid.UUID
    agent_id: uuid.UUID
    question: str = Field(..., min_length=2)
    sources_searched: list[str] = Field(default_factory=list)
    conversation_id: Optional[uuid.UUID] = None


class KnowledgeGapApprove(BaseModel):
    question: Optional[str] = None
    answer: str = Field(..., min_length=1)


class SimulationRunRequest(BaseModel):
    agent_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=180)
    persona: str = Field(default="friendly")
    turns: int = Field(default=3, ge=1, le=10)
    variant_a_prompt: str = ""
    variant_b_prompt: str = ""
    variant_a_model: str = ""
    variant_b_model: str = ""


class CostPolicyUpsert(BaseModel):
    client_id: Optional[uuid.UUID] = None
    agent_id: Optional[uuid.UUID] = None
    daily_budget_usd: float = Field(default=10.0, ge=0.0)
    monthly_budget_usd: float = Field(default=100.0, ge=0.0)
    fallback_model: str = ""
    max_response_tokens: int = Field(default=0, ge=0)
    alert_threshold_pct: int = Field(default=80, ge=1, le=100)
    is_active: bool = True


# ── Conversation Intelligence ─────────────────────────────────────────────────


@router.get("/insights")
def list_insights(
    client_id: Optional[uuid.UUID] = Query(default=None),
    sentiment: Optional[str] = Query(default=None),
    intent: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(ConversationInsight)
        .where(ConversationInsight.agency_id == user.agency_id)
        .order_by(ConversationInsight.analyzed_at.desc())
        .limit(100)
    )
    if client_id:
        stmt = stmt.where(ConversationInsight.client_id == client_id)
    if sentiment:
        stmt = stmt.where(ConversationInsight.sentiment == sentiment)
    if intent:
        stmt = stmt.where(ConversationInsight.intent == intent)
    rows = list(db.scalars(stmt))
    if q:
        needle = q.lower()
        rows = [r for r in rows if needle in r.summary.lower() or needle in r.intent.lower()]
    return [
        {
            "id": str(r.id),
            "conversation_id": str(r.conversation_id),
            "client_id": str(r.client_id),
            "agent_id": str(r.agent_id) if r.agent_id else None,
            "summary": r.summary,
            "intent": r.intent,
            "topics": r.topics,
            "sentiment": r.sentiment,
            "sentiment_score": r.sentiment_score,
            "qa_score": r.qa_score,
            "auto_tags": r.auto_tags,
            "analyzed_at": r.analyzed_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/insights/summary")
def insights_summary(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = list(
        db.scalars(select(ConversationInsight).where(ConversationInsight.agency_id == user.agency_id))
    )
    total = len(rows)
    avg_qa = round(sum(r.qa_score for r in rows) / total, 1) if total else 0.0
    sentiments: dict[str, int] = {}
    intents: dict[str, int] = {}
    for r in rows:
        sentiments[r.sentiment] = sentiments.get(r.sentiment, 0) + 1
        intents[r.intent] = intents.get(r.intent, 0) + 1
    return {
        "total_analyzed": total,
        "avg_qa_score": avg_qa,
        "sentiments": sentiments,
        "top_intents": sorted(intents.items(), key=lambda x: x[1], reverse=True)[:5],
    }


@router.post("/insights/analyze/{conversation_id}")
def trigger_insight_analysis(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.agency_id == user.agency_id,
        )
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    insight = analyze_conversation(db, conv)
    return {
        "id": str(insight.id),
        "conversation_id": str(insight.conversation_id),
        "summary": insight.summary,
        "intent": insight.intent,
        "sentiment": insight.sentiment,
        "qa_score": insight.qa_score,
        "auto_tags": insight.auto_tags,
    }


# ── Knowledge Gap Detector ────────────────────────────────────────────────────


@router.get("/knowledge-gaps")
def list_knowledge_gaps(
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(KnowledgeGap)
        .where(KnowledgeGap.agency_id == user.agency_id)
        .order_by(KnowledgeGap.created_at.desc())
        .limit(100)
    )
    if status:
        stmt = stmt.where(KnowledgeGap.status == status)
    rows = list(db.scalars(stmt))
    return [
        {
            "id": str(g.id),
            "client_id": str(g.client_id),
            "agent_id": str(g.agent_id),
            "question": g.question,
            "sources_searched": g.sources_searched,
            "suggested_question": g.suggested_question,
            "suggested_answer": g.suggested_answer,
            "cluster_label": g.cluster_label,
            "status": g.status,
            "created_at": g.created_at.isoformat(),
        }
        for g in rows
    ]


@router.post("/knowledge-gaps", status_code=201)
def create_knowledge_gap(
    payload: KnowledgeGapCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = db.scalar(
        select(Agent).where(Agent.id == payload.agent_id, Agent.agency_id == user.agency_id)
    )
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    gap = record_knowledge_gap(
        db,
        agency_id=user.agency_id,
        client_id=agent.client_id,
        agent_id=agent.id,
        question=payload.question,
        sources_searched=payload.sources_searched,
        conversation_id=payload.conversation_id,
    )
    return {"id": str(gap.id), "status": gap.status, "cluster_label": gap.cluster_label}


@router.post("/knowledge-gaps/{gap_id}/approve")
def approve_knowledge_gap(
    gap_id: uuid.UUID,
    payload: KnowledgeGapApprove,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    gap = db.scalar(
        select(KnowledgeGap).where(KnowledgeGap.id == gap_id, KnowledgeGap.agency_id == user.agency_id)
    )
    if gap is None:
        raise HTTPException(status_code=404, detail="Knowledge gap not found")

    qa = AgentQA(
        agent_id=gap.agent_id,
        question=(payload.question or gap.suggested_question or gap.question).strip(),
        answer=payload.answer.strip(),
    )
    db.add(qa)
    gap.suggested_question = qa.question
    gap.suggested_answer = qa.answer
    gap.status = "approved"
    db.commit()
    return {"id": str(gap.id), "status": gap.status, "qa_id": str(qa.id)}


@router.post("/knowledge-gaps/{gap_id}/dismiss")
def dismiss_knowledge_gap(
    gap_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    gap = db.scalar(
        select(KnowledgeGap).where(KnowledgeGap.id == gap_id, KnowledgeGap.agency_id == user.agency_id)
    )
    if gap is None:
        raise HTTPException(status_code=404, detail="Knowledge gap not found")
    gap.status = "dismissed"
    db.commit()
    return {"id": str(gap.id), "status": gap.status}


# ── Knowledge Freshness ───────────────────────────────────────────────────────


@router.get("/knowledge-freshness")
def list_url_documents_freshness(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = list(
        db.scalars(
            select(KnowledgeDocument)
            .join(Agent, KnowledgeDocument.agent_id == Agent.id)
            .where(Agent.agency_id == user.agency_id, KnowledgeDocument.source_type == "url")
            .order_by(KnowledgeDocument.created_at.desc())
        )
    )
    return [
        {
            "id": str(d.id),
            "agent_id": str(d.agent_id),
            "filename": d.filename,
            "source_url": d.source_url,
            "content_hash": d.content_hash,
            "last_synced_at": d.last_synced_at.isoformat() if d.last_synced_at else None,
        }
        for d in rows
    ]


@router.post("/knowledge-freshness/{doc_id}/check")
def check_document_freshness(
    doc_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    doc = db.scalar(
        select(KnowledgeDocument)
        .join(Agent, KnowledgeDocument.agent_id == Agent.id)
        .where(KnowledgeDocument.id == doc_id, Agent.agency_id == user.agency_id)
    )
    if doc is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found")
    return check_url_freshness(db, doc)


# ── Simulation & A/B Testing ──────────────────────────────────────────────────


@router.get("/simulations")
def list_simulations(
    agent_id: Optional[uuid.UUID] = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(AgentSimulation)
        .where(AgentSimulation.agency_id == user.agency_id)
        .order_by(AgentSimulation.created_at.desc())
        .limit(50)
    )
    if agent_id:
        stmt = stmt.where(AgentSimulation.agent_id == agent_id)
    rows = list(db.scalars(stmt))
    return [
        {
            "id": str(s.id),
            "agent_id": str(s.agent_id),
            "name": s.name,
            "persona": s.persona,
            "turns": s.turns,
            "variant_a_model": s.variant_a_model,
            "variant_b_model": s.variant_b_model,
            "results": s.results,
            "winner": s.winner,
            "created_by": s.created_by,
            "created_at": s.created_at.isoformat(),
        }
        for s in rows
    ]


@router.post("/simulations/run", status_code=201)
def run_simulation(
    payload: SimulationRunRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = db.scalar(
        select(Agent).where(Agent.id == payload.agent_id, Agent.agency_id == user.agency_id)
    )
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    sim = run_ab_simulation(
        db,
        agency_id=user.agency_id,
        agent=agent,
        name=payload.name,
        persona=payload.persona,
        turns=payload.turns,
        variant_a_prompt=payload.variant_a_prompt,
        variant_b_prompt=payload.variant_b_prompt,
        variant_a_model=payload.variant_a_model,
        variant_b_model=payload.variant_b_model,
        created_by=user.email,
    )
    return {
        "id": str(sim.id),
        "name": sim.name,
        "persona": sim.persona,
        "winner": sim.winner,
        "results": sim.results,
    }


# ── Cost Controller ───────────────────────────────────────────────────────────


@router.get("/cost-policies")
def list_cost_policies(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = list(
        db.scalars(
            select(CostPolicy)
            .where(CostPolicy.agency_id == user.agency_id)
            .order_by(CostPolicy.updated_at.desc())
        )
    )
    return [
        {
            "id": str(p.id),
            "client_id": str(p.client_id) if p.client_id else None,
            "agent_id": str(p.agent_id) if p.agent_id else None,
            "daily_budget_usd": p.daily_budget_usd,
            "monthly_budget_usd": p.monthly_budget_usd,
            "fallback_model": p.fallback_model,
            "max_response_tokens": p.max_response_tokens,
            "alert_threshold_pct": p.alert_threshold_pct,
            "is_active": p.is_active,
        }
        for p in rows
    ]


@router.post("/cost-policies")
def upsert_cost_policy(
    payload: CostPolicyUpsert,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    policy = db.scalar(
        select(CostPolicy).where(
            CostPolicy.agency_id == user.agency_id,
            CostPolicy.client_id == payload.client_id,
            CostPolicy.agent_id == payload.agent_id,
        )
    )
    if policy is None:
        policy = CostPolicy(
            agency_id=user.agency_id,
            client_id=payload.client_id,
            agent_id=payload.agent_id,
        )
        db.add(policy)
    policy.daily_budget_usd = payload.daily_budget_usd
    policy.monthly_budget_usd = payload.monthly_budget_usd
    policy.fallback_model = payload.fallback_model
    policy.max_response_tokens = payload.max_response_tokens
    policy.alert_threshold_pct = payload.alert_threshold_pct
    policy.is_active = payload.is_active
    db.commit()
    db.refresh(policy)
    return {
        "id": str(policy.id),
        "daily_budget_usd": policy.daily_budget_usd,
        "monthly_budget_usd": policy.monthly_budget_usd,
        "fallback_model": policy.fallback_model,
        "max_response_tokens": policy.max_response_tokens,
        "is_active": policy.is_active,
    }


@router.get("/cost-policies/status")
def get_cost_policy_status(
    client_id: Optional[uuid.UUID] = Query(default=None),
    agent_id: Optional[uuid.UUID] = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return evaluate_cost_policy(
        db,
        agency_id=user.agency_id,
        client_id=client_id,
        agent_id=agent_id,
    )
