"""Public Developer REST API authenticated via API Key (Bearer rno_...)."""

import hashlib
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Agent, ApiKey, UsageRecord
from ..services.knowledge import build_system_prompt, retrieve_knowledge
from ..services.memory import format_memory_prompt, retrieve_memories
from ..services.providers import resolve_agent_credentials
from ..services.tools.runner import run_completion
from ..services.webhooks import dispatch_agent_webhooks

router = APIRouter(prefix="/v1", tags=["Public Developer API"])


def _require_api_key(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> ApiKey:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer API key")
    raw = authorization.removeprefix("Bearer ").strip()
    key_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    key = db.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_enabled.is_(True)))
    if not key:
        raise HTTPException(status_code=401, detail="Invalid or disabled API key")
    if key.expires_at and key.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="API key has expired")
    key.last_used_at = datetime.now(timezone.utc)
    db.flush()
    return key


@router.get("/agents")
def public_list_agents(api_key: ApiKey = Depends(_require_api_key), db: Session = Depends(get_db)):
    agents = db.scalars(
        select(Agent).where(Agent.agency_id == api_key.agency_id, Agent.deleted_at.is_(None))
    ).all()
    return [
        {
            "id": str(a.id),
            "name": a.name,
            "role": a.role,
            "status": a.status,
            "provider": a.provider,
            "model": a.model,
        }
        for a in agents
    ]


class PublicChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=16000)
    contact_identifier: str = Field(default="", max_length=255)
    history: list[dict] = []


@router.post("/agents/{agent_id}/chat")
async def public_agent_chat(
    agent_id: uuid.UUID,
    payload: PublicChatRequest,
    api_key: ApiKey = Depends(_require_api_key),
    db: Session = Depends(get_db),
):
    if "write" not in (api_key.scopes or []):
        raise HTTPException(status_code=403, detail="API key lacks 'write' scope")
    agent = db.scalar(
        select(Agent).where(
            Agent.id == agent_id,
            Agent.agency_id == api_key.agency_id,
            Agent.deleted_at.is_(None),
        )
    )
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    creds = resolve_agent_credentials(db, agent)
    if not creds:
        raise HTTPException(status_code=400, detail="Agent has no configured AI provider credentials")

    kb = await retrieve_knowledge(db, agent, payload.message)
    mem = format_memory_prompt(retrieve_memories(db, agent, payload.contact_identifier))
    system_prompt = build_system_prompt(agent, kb.text, with_time=True)
    if mem:
        system_prompt = f"{system_prompt}\n\n{mem}"
    messages = [{"role": "system", "content": system_prompt}]
    for item in payload.history[-20:]:
        if isinstance(item, dict) and item.get("role") in ("user", "assistant") and item.get("content"):
            messages.append({"role": item["role"], "content": str(item["content"])})
    messages.append({"role": "user", "content": payload.message})

    completion = await run_completion(
        db,
        agent,
        creds[0],
        creds[1],
        messages,
        temperature=agent.temperature,
        max_tokens=agent.max_tokens,
    )
    db.add(
        UsageRecord(
            agency_id=agent.agency_id,
            client_id=agent.client_id,
            agent_id=agent.id,
            model=agent.model,
            input_tokens=completion.input_tokens,
            output_tokens=completion.output_tokens,
            cost_usd=completion.cost_usd,
        )
    )
    await dispatch_agent_webhooks(
        db,
        agent.id,
        "message.sent",
        {"reply": completion.text, "contact_identifier": payload.contact_identifier},
    )
    db.commit()
    return {
        "reply": completion.text,
        "sources": kb.sources,
        "tool_calls": completion.tool_calls or [],
        "usage": {
            "input_tokens": completion.input_tokens,
            "output_tokens": completion.output_tokens,
            "cost_usd": completion.cost_usd,
            "duration_ms": completion.duration_ms,
        },
    }
