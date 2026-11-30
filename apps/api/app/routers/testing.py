"""Testing Studio saved sessions, autonomous tool approvals, and multi-step tasks."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, AgentApproval, AgentTask, AgentTool, TestSession, User
from ..services.knowledge import build_system_prompt, retrieve_knowledge
from ..services.memory import format_memory_prompt, retrieve_memories
from ..services.providers import resolve_agent_credentials
from ..services.tools.loop import execute_spec
from ..services.tools.runner import run_completion
from ..services.tools.specs import build_tool_specs, find_spec

router = APIRouter(prefix="/agents/{agent_id}", tags=["Testing & Autonomous"])


def _owned_agent(db: Session, user: User, agent_id: uuid.UUID) -> Agent:
    agent = db.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.agency_id == user.agency_id, Agent.deleted_at.is_(None))
    )
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


# ---------------------------------------------------------------------------
# Saved Test Sessions
# ---------------------------------------------------------------------------

class TestSessionCreate(BaseModel):
    name: str = Field(default="Test Session", max_length=180)
    messages: list[dict] = []
    model_used: str = ""
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float | None = None


@router.get("/test-sessions")
def list_test_sessions(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _owned_agent(db, user, agent_id)
    rows = db.scalars(
        select(TestSession).where(TestSession.agent_id == agent.id).order_by(TestSession.created_at.desc()).limit(50)
    ).all()
    return [
        {
            "id": str(s.id),
            "name": s.name,
            "messages": s.messages,
            "model_used": s.model_used,
            "total_input_tokens": s.total_input_tokens,
            "total_output_tokens": s.total_output_tokens,
            "total_cost_usd": float(s.total_cost_usd) if s.total_cost_usd is not None else None,
            "created_at": s.created_at,
        }
        for s in rows
    ]


@router.post("/test-sessions", status_code=status.HTTP_201_CREATED)
def create_test_session(
    agent_id: uuid.UUID,
    payload: TestSessionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    row = TestSession(
        agent_id=agent.id,
        agency_id=user.agency_id,
        created_by=user.id,
        name=payload.name.strip() or "Test Session",
        messages=payload.messages,
        model_used=payload.model_used or agent.model,
        total_input_tokens=payload.total_input_tokens,
        total_output_tokens=payload.total_output_tokens,
        total_cost_usd=payload.total_cost_usd,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": str(row.id),
        "name": row.name,
        "messages": row.messages,
        "model_used": row.model_used,
        "total_input_tokens": row.total_input_tokens,
        "total_output_tokens": row.total_output_tokens,
        "total_cost_usd": float(row.total_cost_usd) if row.total_cost_usd is not None else None,
        "created_at": row.created_at,
    }


@router.delete("/test-sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_test_session(
    agent_id: uuid.UUID, session_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _owned_agent(db, user, agent_id)
    row = db.scalar(select(TestSession).where(TestSession.id == session_id, TestSession.agent_id == agent.id))
    if not row:
        raise HTTPException(status_code=404, detail="Test session not found")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Human-in-the-loop Approvals
# ---------------------------------------------------------------------------

class ApprovalDecision(BaseModel):
    decision: str = Field(pattern=r"^(approved|rejected)$")
    note: str = Field(default="", max_length=1000)


def _approval_out(a: AgentApproval) -> dict:
    return {
        "id": str(a.id),
        "agent_id": str(a.agent_id),
        "tool_name": a.tool_name,
        "arguments": a.arguments,
        "status": a.status,
        "review_note": a.review_note,
        "result": a.result,
        "created_at": a.created_at,
        "reviewed_at": a.reviewed_at,
    }


@router.get("/approvals")
def list_approvals(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _owned_agent(db, user, agent_id)
    rows = db.scalars(
        select(AgentApproval).where(AgentApproval.agent_id == agent.id).order_by(AgentApproval.created_at.desc()).limit(100)
    ).all()
    return [_approval_out(r) for r in rows]


@router.post("/approvals/{approval_id}/decide")
async def decide_approval(
    agent_id: uuid.UUID,
    approval_id: uuid.UUID,
    payload: ApprovalDecision,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    row = db.scalar(
        select(AgentApproval).where(AgentApproval.id == approval_id, AgentApproval.agent_id == agent.id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="Approval request has already been decided")
    row.status = payload.decision
    row.reviewed_by = user.id
    row.review_note = payload.note.strip()
    row.reviewed_at = datetime.now(timezone.utc)
    if payload.decision == "approved":
        tool_rows = db.scalars(select(AgentTool).where(AgentTool.agent_id == agent.id, AgentTool.enabled.is_(True))).all()
        specs = build_tool_specs(list(tool_rows))
        spec = find_spec(specs, row.tool_name)
        if spec is None:
            row.result = f"Tool '{row.tool_name}' is no longer enabled."
        else:
            result_text, _, _ = await execute_spec(spec, row.arguments or {})
            row.result = result_text
    db.commit()
    db.refresh(row)
    return _approval_out(row)


# ---------------------------------------------------------------------------
# Autonomous Multi-Step Tasks
# ---------------------------------------------------------------------------

class TaskCreate(BaseModel):
    title: str = Field(default="Autonomous Task", max_length=200)
    input_text: str = Field(min_length=1, max_length=8000)


def _task_out(t: AgentTask) -> dict:
    return {
        "id": str(t.id),
        "agent_id": str(t.agent_id),
        "target_agent_id": str(t.target_agent_id) if t.target_agent_id else None,
        "title": t.title,
        "input_text": t.input_text,
        "output_text": t.output_text,
        "status": t.status,
        "steps": t.steps or [],
        "error": t.error,
        "tokens_used": t.tokens_used,
        "cost_usd": float(t.cost_usd) if t.cost_usd is not None else None,
        "created_at": t.created_at,
        "completed_at": t.completed_at,
    }


@router.get("/tasks")
def list_tasks(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _owned_agent(db, user, agent_id)
    rows = db.scalars(
        select(AgentTask).where(AgentTask.agent_id == agent.id).order_by(AgentTask.created_at.desc()).limit(100)
    ).all()
    return [_task_out(r) for r in rows]


@router.post("/tasks", status_code=status.HTTP_201_CREATED)
async def run_task(
    agent_id: uuid.UUID,
    payload: TaskCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    creds = resolve_agent_credentials(db, agent)
    if not creds:
        raise HTTPException(status_code=400, detail="No AI provider credentials configured for this agent")
    task = AgentTask(
        agent_id=agent.id,
        agency_id=user.agency_id,
        title=payload.title.strip() or "Autonomous Task",
        input_text=payload.input_text.strip(),
        status="running",
        steps=[{"step": "plan", "status": "running"}],
    )
    db.add(task)
    db.flush()
    try:
        kb = await retrieve_knowledge(db, agent, payload.input_text)
        mem = format_memory_prompt(retrieve_memories(db, agent))
        system_prompt = build_system_prompt(agent, kb.text, with_time=True)
        if mem:
            system_prompt = f"{system_prompt}\n\n{mem}"
        completion = await run_completion(
            db,
            agent,
            creds[0],
            creds[1],
            [{"role": "system", "content": system_prompt}, {"role": "user", "content": payload.input_text}],
            temperature=agent.temperature,
            max_tokens=agent.max_tokens,
        )
        task.output_text = completion.text
        task.status = "completed"
        task.tokens_used = completion.input_tokens + completion.output_tokens
        task.cost_usd = completion.cost_usd
        task.steps = [
            {"step": "knowledge_rag", "sources": len(kb.sources)},
            *[{"step": "tool_call", **tc} for tc in (completion.tool_calls or [])],
            {"step": "completed", "duration_ms": completion.duration_ms},
        ]
        task.completed_at = datetime.now(timezone.utc)
    except Exception as exc:
        task.status = "failed"
        task.error = str(exc)[:1000]
        task.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(task)
    return _task_out(task)
