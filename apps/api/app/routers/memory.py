"""Agent long-term memory endpoints."""

import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, AgentMemory, User
from ..services.memory import save_memory

router = APIRouter(prefix="/agents/{agent_id}/memories", tags=["Memory"])


def _owned_agent(db: Session, user: User, agent_id: uuid.UUID) -> Agent:
    agent = db.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.agency_id == user.agency_id, Agent.deleted_at.is_(None))
    )
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


class MemoryCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    kind: str = Field(default="fact", pattern=r"^(fact|summary|preference)$")
    contact_identifier: str = Field(default="", max_length=255)
    retention_days: int | None = Field(default=None, ge=0, le=3650)


class MemoryUpdate(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    kind: str | None = Field(default=None, pattern=r"^(fact|summary|preference)$")


def _out(m: AgentMemory) -> dict:
    return {
        "id": str(m.id),
        "agent_id": str(m.agent_id),
        "contact_identifier": m.contact_identifier,
        "kind": m.kind,
        "content": m.content,
        "expires_at": m.expires_at,
        "created_at": m.created_at,
        "updated_at": m.updated_at,
    }


@router.get("")
def list_memories(
    agent_id: uuid.UUID,
    contact: str | None = Query(default=None),
    kind: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    stmt = select(AgentMemory).where(AgentMemory.agent_id == agent.id, AgentMemory.agency_id == user.agency_id)
    if contact is not None:
        stmt = stmt.where(AgentMemory.contact_identifier == contact)
    if kind:
        stmt = stmt.where(AgentMemory.kind == kind)
    rows = db.scalars(stmt.order_by(AgentMemory.updated_at.desc()).limit(200)).all()
    return [_out(r) for r in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_memory(
    agent_id: uuid.UUID,
    payload: MemoryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    row = save_memory(
        db,
        agent,
        payload.content,
        kind=payload.kind,
        contact_identifier=payload.contact_identifier,
        retention_days=payload.retention_days,
    )
    db.commit()
    db.refresh(row)
    return _out(row)


@router.patch("/{memory_id}")
def update_memory(
    agent_id: uuid.UUID,
    memory_id: uuid.UUID,
    payload: MemoryUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    row = db.scalar(
        select(AgentMemory).where(
            AgentMemory.id == memory_id,
            AgentMemory.agent_id == agent.id,
            AgentMemory.agency_id == user.agency_id,
        )
    )
    if not row:
        raise HTTPException(status_code=404, detail="Memory not found")
    if payload.content is not None:
        row.content = payload.content.strip()
    if payload.kind is not None:
        row.kind = payload.kind
    db.commit()
    db.refresh(row)
    return _out(row)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    agent_id: uuid.UUID,
    memory_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    row = db.scalar(
        select(AgentMemory).where(
            AgentMemory.id == memory_id,
            AgentMemory.agent_id == agent.id,
            AgentMemory.agency_id == user.agency_id,
        )
    )
    if not row:
        raise HTTPException(status_code=404, detail="Memory not found")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
