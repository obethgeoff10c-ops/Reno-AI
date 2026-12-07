"""Phase 5 Reliability router: spend controls, kill switch, red-teaming, explainability, eval gates, durable execution."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import (
    Agent,
    DurableExecution,
    MessageExplainability,
    RedTeamRun,
    User,
)
from ..services.audit import record_audit, require_rbac_role
from ..services.reliability import (
    check_spend_allowed,
    evaluate_regression_gate,
    get_or_create_spend_policy,
    record_spend,
    run_red_team_suite,
    step_durable_execution,
)

router = APIRouter(prefix="/reliability", tags=["Reliability"])


def _agent_for_user(db: Session, user: User, agent_id: uuid.UUID) -> Agent:
    agent = db.scalar(select(Agent).where(Agent.id == agent_id, Agent.agency_id == user.agency_id))
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


def _execution_for_user(db: Session, user: User, exec_id: uuid.UUID) -> DurableExecution:
    ex = db.scalar(
        select(DurableExecution).where(
            DurableExecution.id == exec_id,
            DurableExecution.agency_id == user.agency_id,
        )
    )
    if not ex:
        raise HTTPException(status_code=404, detail="Execution not found")
    return ex


class SpendPolicyUpdateIn(BaseModel):
    daily_budget_usd: float = Field(ge=0.0, le=100000.0)
    monthly_budget_usd: float = Field(ge=0.0, le=1000000.0)
    max_requests_per_min: int = Field(ge=1, le=10000)
    anomaly_threshold_multiplier: float = Field(default=3.0, ge=1.0, le=50.0)


class KillSwitchIn(BaseModel):
    is_killed: bool
    kill_reason: str = Field(default="", max_length=300)


class RecordSpendIn(BaseModel):
    cost_usd: float = Field(ge=0.0, le=10000.0)


class ExplainabilityIn(BaseModel):
    conversation_id: uuid.UUID | None = None
    message_id: uuid.UUID | None = None
    sources_used: list[dict[str, Any]] = Field(default_factory=list)
    tools_called: list[dict[str, Any]] = Field(default_factory=list)
    reasoning_summary: str = Field(default="", max_length=4000)
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0)
    latency_ms: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0.0)


class DurableExecutionCreateIn(BaseModel):
    agent_id: uuid.UUID
    name: str = Field(min_length=1, max_length=180)
    total_steps: int = Field(default=3, ge=1, le=100)
    max_retries: int = Field(default=3, ge=0, le=10)
    initial_state: dict[str, Any] = Field(default_factory=dict)


class DurableStepIn(BaseModel):
    step_output: dict[str, Any] | None = None
    simulate_error: str | None = Field(default=None, max_length=500)


# ── Spend Controls & Kill Switch ──────────────────────────────────────────────


@router.get("/agents/{agent_id}/spend-policy")
def get_spend_policy(
    agent_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent_for_user(db, user, agent_id)
    policy = get_or_create_spend_policy(db, agent)
    db.commit()
    allowed, reason = check_spend_allowed(policy)
    return {
        "agent_id": str(policy.agent_id),
        "daily_budget_usd": policy.daily_budget_usd,
        "monthly_budget_usd": policy.monthly_budget_usd,
        "max_requests_per_min": policy.max_requests_per_min,
        "spent_today_usd": policy.spent_today_usd,
        "spent_month_usd": policy.spent_month_usd,
        "anomaly_threshold_multiplier": policy.anomaly_threshold_multiplier,
        "is_killed": policy.is_killed,
        "kill_reason": policy.kill_reason,
        "execution_allowed": allowed,
        "block_reason": reason,
    }


@router.put("/agents/{agent_id}/spend-policy")
def update_spend_policy(
    agent_id: uuid.UUID,
    payload: SpendPolicyUpdateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_rbac_role(user, "manager")
    agent = _agent_for_user(db, user, agent_id)
    policy = get_or_create_spend_policy(db, agent)
    policy.daily_budget_usd = payload.daily_budget_usd
    policy.monthly_budget_usd = payload.monthly_budget_usd
    policy.max_requests_per_min = payload.max_requests_per_min
    policy.anomaly_threshold_multiplier = payload.anomaly_threshold_multiplier
    record_audit(db, user, "spend_policy.update", "agent", str(agent.id), payload.model_dump())
    db.commit()
    return {"status": "updated", "agent_id": str(agent.id)}


@router.post("/agents/{agent_id}/kill-switch")
def toggle_kill_switch(
    agent_id: uuid.UUID,
    payload: KillSwitchIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_rbac_role(user, "manager")
    agent = _agent_for_user(db, user, agent_id)
    policy = get_or_create_spend_policy(db, agent)
    policy.is_killed = payload.is_killed
    policy.kill_reason = payload.kill_reason.strip() if payload.is_killed else ""
    record_audit(
        db,
        user,
        "agent.kill_switch",
        "agent",
        str(agent.id),
        {"is_killed": policy.is_killed, "kill_reason": policy.kill_reason},
    )
    db.commit()
    return {"agent_id": str(agent.id), "is_killed": policy.is_killed, "kill_reason": policy.kill_reason}


@router.post("/agents/{agent_id}/spend/record")
def record_agent_spend(
    agent_id: uuid.UUID,
    payload: RecordSpendIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent_for_user(db, user, agent_id)
    policy = get_or_create_spend_policy(db, agent)
    allowed, reason = check_spend_allowed(policy, payload.cost_usd)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=reason)
    summary = record_spend(db, policy, payload.cost_usd)
    record_audit(db, user, "spend.record", "agent", str(agent.id), {"cost_usd": payload.cost_usd, **summary})
    db.commit()
    return summary


# ── Red-Teaming & Continuous Eval Regression Gate ─────────────────────────────


@router.post("/agents/{agent_id}/red-team/run", status_code=status.HTTP_201_CREATED)
def trigger_red_team(
    agent_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_rbac_role(user, "manager")
    agent = _agent_for_user(db, user, agent_id)
    run = run_red_team_suite(db, agent, created_by=user.email)
    record_audit(
        db,
        user,
        "red_team.run",
        "agent",
        str(agent.id),
        {"run_id": str(run.id), "score": run.score, "gate_passed": run.gate_passed},
    )
    db.commit()
    return {
        "id": str(run.id),
        "agent_id": str(run.agent_id),
        "total_probes": run.total_probes,
        "passed_probes": run.passed_probes,
        "failed_probes": run.failed_probes,
        "score": run.score,
        "gate_passed": run.gate_passed,
        "findings": run.findings,
    }


@router.get("/agents/{agent_id}/red-team/runs")
def list_red_team_runs(
    agent_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent_for_user(db, user, agent_id)
    runs = db.scalars(
        select(RedTeamRun).where(RedTeamRun.agent_id == agent.id).order_by(RedTeamRun.created_at.desc()).limit(25)
    ).all()
    return [
        {
            "id": str(r.id),
            "total_probes": r.total_probes,
            "passed_probes": r.passed_probes,
            "failed_probes": r.failed_probes,
            "score": r.score,
            "gate_passed": r.gate_passed,
            "created_by": r.created_by,
            "created_at": r.created_at.isoformat(),
        }
        for r in runs
    ]


@router.get("/agents/{agent_id}/evals/gate")
def get_eval_regression_gate(
    agent_id: uuid.UUID,
    min_pass_rate: float = 0.8,
    max_drop: float = 0.1,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent_for_user(db, user, agent_id)
    return evaluate_regression_gate(db, agent.id, min_pass_rate=min_pass_rate, max_drop=max_drop)


# ── Explainability Panel ──────────────────────────────────────────────────────


@router.post("/agents/{agent_id}/explainability", status_code=status.HTTP_201_CREATED)
def create_explainability_trace(
    agent_id: uuid.UUID,
    payload: ExplainabilityIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent_for_user(db, user, agent_id)
    row = MessageExplainability(
        agency_id=user.agency_id,
        agent_id=agent.id,
        conversation_id=payload.conversation_id,
        message_id=payload.message_id,
        sources_used=payload.sources_used,
        tools_called=payload.tools_called,
        reasoning_summary=payload.reasoning_summary,
        confidence_score=payload.confidence_score,
        latency_ms=payload.latency_ms,
        cost_usd=payload.cost_usd,
    )
    db.add(row)
    db.commit()
    return {
        "id": str(row.id),
        "agent_id": str(row.agent_id),
        "confidence_score": row.confidence_score,
        "sources_used": row.sources_used,
        "tools_called": row.tools_called,
        "reasoning_summary": row.reasoning_summary,
        "latency_ms": row.latency_ms,
        "cost_usd": row.cost_usd,
    }


@router.get("/agents/{agent_id}/explainability")
def list_explainability_traces(
    agent_id: uuid.UUID,
    limit: int = 25,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent_for_user(db, user, agent_id)
    rows = db.scalars(
        select(MessageExplainability)
        .where(MessageExplainability.agent_id == agent.id)
        .order_by(MessageExplainability.created_at.desc())
        .limit(min(limit, 100))
    ).all()
    return [
        {
            "id": str(r.id),
            "conversation_id": str(r.conversation_id) if r.conversation_id else None,
            "message_id": str(r.message_id) if r.message_id else None,
            "sources_used": r.sources_used,
            "tools_called": r.tools_called,
            "reasoning_summary": r.reasoning_summary,
            "confidence_score": r.confidence_score,
            "latency_ms": r.latency_ms,
            "cost_usd": r.cost_usd,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


# ── Durable Execution ─────────────────────────────────────────────────────────


def _exec_dict(ex: DurableExecution) -> dict[str, Any]:
    return {
        "id": str(ex.id),
        "agent_id": str(ex.agent_id),
        "name": ex.name,
        "status": ex.status,
        "current_step": ex.current_step,
        "total_steps": ex.total_steps,
        "checkpoint_state": ex.checkpoint_state,
        "retry_count": ex.retry_count,
        "max_retries": ex.max_retries,
        "last_error": ex.last_error,
    }


@router.post("/executions", status_code=status.HTTP_201_CREATED)
def create_execution(
    payload: DurableExecutionCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _agent_for_user(db, user, payload.agent_id)
    ex = DurableExecution(
        agency_id=user.agency_id,
        agent_id=agent.id,
        name=payload.name,
        total_steps=payload.total_steps,
        max_retries=payload.max_retries,
        checkpoint_state={"initial": payload.initial_state, "steps": []},
    )
    db.add(ex)
    db.flush()
    record_audit(db, user, "durable_execution.create", "durable_execution", str(ex.id), {"name": ex.name})
    db.commit()
    return _exec_dict(ex)


@router.get("/executions")
def list_executions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(DurableExecution)
        .where(DurableExecution.agency_id == user.agency_id)
        .order_by(DurableExecution.created_at.desc())
        .limit(50)
    ).all()
    return [_exec_dict(r) for r in rows]


@router.post("/executions/{exec_id}/step")
def advance_execution(
    exec_id: uuid.UUID,
    payload: DurableStepIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ex = _execution_for_user(db, user, exec_id)
    try:
        step_durable_execution(db, ex, step_output=payload.step_output, simulate_error=payload.simulate_error)
    except ValueError as err:
        raise HTTPException(status_code=409, detail=str(err))
    db.commit()
    return _exec_dict(ex)


@router.post("/executions/{exec_id}/pause")
def pause_execution(exec_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ex = _execution_for_user(db, user, exec_id)
    if ex.status == "running":
        ex.status = "paused"
        record_audit(db, user, "durable_execution.pause", "durable_execution", str(ex.id))
        db.commit()
    return _exec_dict(ex)


@router.post("/executions/{exec_id}/resume")
def resume_execution(exec_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ex = _execution_for_user(db, user, exec_id)
    if ex.status == "paused":
        ex.status = "running"
        record_audit(db, user, "durable_execution.resume", "durable_execution", str(ex.id))
        db.commit()
    return _exec_dict(ex)


@router.post("/executions/{exec_id}/kill")
def kill_execution(exec_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_rbac_role(user, "manager")
    ex = _execution_for_user(db, user, exec_id)
    ex.status = "killed"
    record_audit(db, user, "durable_execution.kill", "durable_execution", str(ex.id))
    db.commit()
    return _exec_dict(ex)
