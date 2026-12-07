<<<<<<< HEAD
"""Long-term agent memory management.

Short-term memory is handled by the sliding window of conversation messages
(``agent.memory_limit``). Long-term memory stores durable facts, conversation
summaries, and user preferences in ``agent_memories``, isolated per
(agency_id, agent_id, contact_identifier).
"""

from datetime import datetime, timedelta, timezone
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Agent, AgentMemory


def retrieve_memories(
    db: Session,
    agent: Agent,
    contact_identifier: str = "",
    *,
    limit: int = 20,
) -> list[AgentMemory]:
    """Return active (non-expired) memories for this agent and optional contact."""
    if not getattr(agent, "memory_enabled", False):
        return []
    now = datetime.now(timezone.utc)
    stmt = (
        select(AgentMemory)
        .where(
            AgentMemory.agent_id == agent.id,
            AgentMemory.agency_id == agent.agency_id,
=======
"""Long-term per-contact, per-agent, and shared org memory with TTL retention."""

from datetime import timedelta
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import Agent, AgentMemory, now_utc


def recall_memories(
    db: Session,
    agent: Agent,
    contact_id: uuid.UUID | None = None,
    *,
    limit: int = 25,
) -> list[AgentMemory]:
    """Return active (non-expired) memories scoped to this agent, client org, and optional contact."""
    now = now_utc()
    stmt = (
        select(AgentMemory)
        .where(
            AgentMemory.client_id == agent.client_id,
            or_(AgentMemory.agent_id == agent.id, AgentMemory.agent_id.is_(None)),
>>>>>>> baf0d9b (feat(reno-ai): expand autonomous AI platform, voice integrations, intelligence and governance)
            or_(AgentMemory.expires_at.is_(None), AgentMemory.expires_at > now),
        )
        .order_by(AgentMemory.updated_at.desc())
        .limit(limit)
    )
<<<<<<< HEAD
    if contact_identifier:
        stmt = stmt.where(
            or_(
                AgentMemory.contact_identifier == contact_identifier,
                AgentMemory.contact_identifier == "",
            )
        )
    else:
        stmt = stmt.where(AgentMemory.contact_identifier == "")
    return list(db.scalars(stmt).all())


def format_memory_prompt(memories: list[AgentMemory]) -> str:
    """Format long-term memories into a concise system prompt section."""
    if not memories:
        return ""
    lines = ["## Long-Term Memory"]
    for mem in memories:
        prefix = f"[{mem.kind}]"
        if mem.contact_identifier:
            prefix = f"[{mem.kind} · {mem.contact_identifier}]"
        lines.append(f"- {prefix} {mem.content}")
    return "\n".join(lines)


def save_memory(
    db: Session,
    agent: Agent,
    content: str,
    *,
    kind: str = "fact",
    contact_identifier: str = "",
    conversation_id=None,
    retention_days: int | None = None,
) -> AgentMemory:
    """Persist a new long-term memory item with configurable retention."""
    days = retention_days if retention_days is not None else getattr(agent, "memory_retention_days", 90)
    expires_at = datetime.now(timezone.utc) + timedelta(days=days) if days and days > 0 else None
    row = AgentMemory(
        agent_id=agent.id,
        agency_id=agent.agency_id,
        conversation_id=conversation_id,
        contact_identifier=contact_identifier.strip(),
        kind=kind if kind in ("fact", "summary", "preference") else "fact",
        content=content.strip(),
        expires_at=expires_at,
    )
    db.add(row)
    db.flush()
    return row
=======
    if contact_id is not None:
        stmt = stmt.where(or_(AgentMemory.contact_id == contact_id, AgentMemory.contact_id.is_(None)))
    else:
        stmt = stmt.where(AgentMemory.contact_id.is_(None))
    return list(db.scalars(stmt).all())


def memory_context(db: Session, agent: Agent, contact_id: uuid.UUID | None = None) -> str:
    """Format recalled memories as a system-prompt section, or empty string if none."""
    items = recall_memories(db, agent, contact_id)
    if not items:
        return ""
    heading = "Memoria a largo plazo" if agent.prompt_language == "es" else "Long-term memory"
    lines = [f"- {item.key}: {item.value}" for item in items]
    return f"## {heading}\n" + "\n".join(lines)


def upsert_memory(
    db: Session,
    agent: Agent,
    key: str,
    value: str,
    *,
    scope: str = "agent",
    contact_id: uuid.UUID | None = None,
    ttl_days: int | None = None,
) -> AgentMemory:
    """Create or update a memory entry. scope='org' stores shared client memory (agent_id=None)."""
    target_agent_id = None if scope == "org" else agent.id
    expires_at = (now_utc() + timedelta(days=ttl_days)) if ttl_days and ttl_days > 0 else None
    existing = db.scalar(
        select(AgentMemory).where(
            AgentMemory.client_id == agent.client_id,
            AgentMemory.agent_id == target_agent_id,
            AgentMemory.contact_id == contact_id,
            AgentMemory.key == key.strip(),
        )
    )
    if existing:
        existing.value = value.strip()
        existing.expires_at = expires_at
        return existing
    entry = AgentMemory(
        agency_id=agent.agency_id,
        client_id=agent.client_id,
        agent_id=target_agent_id,
        contact_id=contact_id,
        key=key.strip(),
        value=value.strip(),
        expires_at=expires_at,
    )
    db.add(entry)
    return entry
>>>>>>> baf0d9b (feat(reno-ai): expand autonomous AI platform, voice integrations, intelligence and governance)
