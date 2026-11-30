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
            or_(AgentMemory.expires_at.is_(None), AgentMemory.expires_at > now),
        )
        .order_by(AgentMemory.updated_at.desc())
        .limit(limit)
    )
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
