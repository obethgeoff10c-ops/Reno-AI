"""Phase 3 endpoints: long-term memory, multi-agent delegation, and workflows with HITL approvals."""

from datetime import datetime
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, AgentDelegate, AgentMemory, Client, User, Workflow, WorkflowRun
from ..services.audit import record_audit
from ..services.memory import recall_memories, upsert_memory
from ..services.workflows import resolve_approval, start_workflow_run
from .agents import _agent


router = APIRouter(tags=["Phase 3"])


class MemoryIn(BaseModel):
    key: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=4000)
    scope: Literal["agent", "org"] = "agent"
    ttl_days: int | None = Field(default=None, ge=1, le=3650)


class MemoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    agent_id: uuid.UUID | None
    contact_id: uuid.UUID | None
    key: str
    value: str
    expires_at: datetime | None
    created_at: datetime


class DelegateIn(BaseModel):
    target_agent_id: uuid.UUID
    name: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=500)


class DelegateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    agent_id: uuid.UUID
    target_agent_id: uuid.UUID
    name: str
    description: str
    created_at: datetime


class WorkflowStepIn(BaseModel):
    type: Literal["agent_prompt", "human_approval"] = "agent_prompt"
    prompt: str = Field(default="", max_length=4000)


class WorkflowIn(BaseModel):
    client_id: uuid.UUID
    agent_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=180)
    trigger_type: Literal["manual", "webhook", "schedule"] = "manual"
    steps: list[WorkflowStepIn] = Field(default_factory=list, min_length=1, max_length=20)
    is_active: bool = True


class WorkflowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    client_id: uuid.UUID
    agent_id: uuid.UUID | None
    name: str
    trigger_type: str
    steps: list[dict]
    is_active: bool
    created_at: datetime


class WorkflowRunIn(BaseModel):
    input: str = Field(default="", max_length=4000)


class WorkflowApprovalIn(BaseModel):
    approved: bool
    note: str = Field(default="", max_length=1000)


class WorkflowRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    workflow_id: uuid.UUID
    status: str
    current_step: int
    context: dict
    step_logs: list[dict]
    created_at: datetime
    updated_at: datetime


# --- Long-term & Shared Memory -----------------------------------------------


@router.get("/agents/{agent_id}/memories", response_model=list[MemoryOut])
def list_memories(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    return recall_memories(db, agent, limit=100)


@router.post("/agents/{agent_id}/memories", response_model=MemoryOut, status_code=status.HTTP_201_CREATED)
def create_memory(
    agent_id: uuid.UUID, payload: MemoryIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    entry = upsert_memory(
        db, agent, payload.key, payload.value, scope=payload.scope, ttl_days=payload.ttl_days
    )
    record_audit(db, user, "memory.upsert", "agent", str(agent.id), {"key": payload.key, "scope": payload.scope})
    db.commit()
    db.refresh(entry)
    return entry


@router.delete("/agents/{agent_id}/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    agent_id: uuid.UUID, memory_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    entry = db.scalar(
        select(AgentMemory).where(AgentMemory.id == memory_id, AgentMemory.client_id == agent.client_id)
    )
    if not entry:
        raise HTTPException(status_code=404, detail="Memory not found")
    db.delete(entry)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Multi-Agent Delegation --------------------------------------------------


@router.get("/agents/{agent_id}/delegates", response_model=list[DelegateOut])
def list_delegates(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _agent(db, user, agent_id)
    return list(db.scalars(select(AgentDelegate).where(AgentDelegate.agent_id == agent.id)).all())


@router.post("/agents/{agent_id}/delegates", response_model=DelegateOut, status_code=status.HTTP_201_CREATED)
def add_delegate(
    agent_id: uuid.UUID, payload: DelegateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    if payload.target_agent_id == agent.id:
        raise HTTPException(status_code=422, detail="An agent cannot delegate to itself")
    target = db.scalar(
        select(Agent).where(Agent.id == payload.target_agent_id, Agent.agency_id == user.agency_id, Agent.deleted_at.is_(None))
    )
    if not target:
        raise HTTPException(status_code=404, detail="Target specialist agent not found")
    link = AgentDelegate(
        agent_id=agent.id,
        target_agent_id=target.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
    )
    db.add(link)
    record_audit(db, user, "delegate.add", "agent", str(agent.id), {"target_agent_id": str(target.id), "name": link.name})
    db.commit()
    db.refresh(link)
    return link


@router.delete("/agents/{agent_id}/delegates/{delegate_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_delegate(
    agent_id: uuid.UUID, delegate_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    agent = _agent(db, user, agent_id)
    link = db.scalar(select(AgentDelegate).where(AgentDelegate.id == delegate_id, AgentDelegate.agent_id == agent.id))
    if not link:
        raise HTTPException(status_code=404, detail="Delegate link not found")
    db.delete(link)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Workflows & Human-in-the-Loop -------------------------------------------


@router.get("/workflows", response_model=list[WorkflowOut])
def list_workflows(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return list(
        db.scalars(select(Workflow).where(Workflow.agency_id == user.agency_id).order_by(Workflow.created_at.desc())).all()
    )


@router.post("/workflows", response_model=WorkflowOut, status_code=status.HTTP_201_CREATED)
def create_workflow(payload: WorkflowIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    client = db.scalar(select(Client).where(Client.id == payload.client_id, Client.agency_id == user.agency_id))
    if not client:
        raise HTTPException(status_code=400, detail="Selected client does not exist")
    if payload.agent_id:
        _agent(db, user, payload.agent_id)
    wf = Workflow(
        agency_id=user.agency_id,
        client_id=payload.client_id,
        agent_id=payload.agent_id,
        name=payload.name.strip(),
        trigger_type=payload.trigger_type,
        steps=[s.model_dump() for s in payload.steps],
        is_active=payload.is_active,
    )
    db.add(wf)
    record_audit(db, user, "workflow.create", "workflow", str(wf.id), {"name": wf.name})
    db.commit()
    db.refresh(wf)
    return wf


@router.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workflow(workflow_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    wf = db.scalar(select(Workflow).where(Workflow.id == workflow_id, Workflow.agency_id == user.agency_id))
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    db.delete(wf)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/workflows/{workflow_id}/runs", response_model=list[WorkflowRunOut])
def list_workflow_runs(workflow_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    wf = db.scalar(select(Workflow).where(Workflow.id == workflow_id, Workflow.agency_id == user.agency_id))
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return list(
        db.scalars(select(WorkflowRun).where(WorkflowRun.workflow_id == wf.id).order_by(WorkflowRun.created_at.desc()).limit(25)).all()
    )


@router.post("/workflows/{workflow_id}/run", response_model=WorkflowRunOut, status_code=status.HTTP_201_CREATED)
async def run_workflow(
    workflow_id: uuid.UUID, payload: WorkflowRunIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    wf = db.scalar(select(Workflow).where(Workflow.id == workflow_id, Workflow.agency_id == user.agency_id))
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    run = await start_workflow_run(db, wf, payload.input)
    record_audit(db, user, "workflow.run", "workflow", str(wf.id), {"run_id": str(run.id), "status": run.status})
    db.commit()
    db.refresh(run)
    return run


@router.post("/workflows/runs/{run_id}/approve", response_model=WorkflowRunOut)
async def approve_workflow_run(
    run_id: uuid.UUID, payload: WorkflowApprovalIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    run = db.scalar(select(WorkflowRun).where(WorkflowRun.id == run_id))
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    wf = db.scalar(select(Workflow).where(Workflow.id == run.workflow_id, Workflow.agency_id == user.agency_id))
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    if run.status != "waiting_approval":
        raise HTTPException(status_code=409, detail="This workflow run is not waiting for approval")
    updated = await resolve_approval(db, wf, run, payload.approved, payload.note)
    record_audit(
        db, user, "workflow.approve" if payload.approved else "workflow.reject", "workflow", str(wf.id),
        {"run_id": str(run.id), "status": updated.status},
    )
    db.commit()
    db.refresh(updated)
    return updated
