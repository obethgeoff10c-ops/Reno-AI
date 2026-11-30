"""Developer features: API keys, outbound agent webhooks, and API usage monitoring."""

import hashlib
import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, AgentWebhook, ApiKey, UsageRecord, User
from ..services.webhooks import dispatch_agent_webhooks

router = APIRouter(prefix="/developer", tags=["Developer"])


def _hash_secret(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# API Keys
# ---------------------------------------------------------------------------

class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    scopes: list[str] = Field(default_factory=lambda: ["read", "write"])


class ApiKeyUpdate(BaseModel):
    is_enabled: bool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=180)


def _key_out(row: ApiKey) -> dict:
    return {
        "id": str(row.id),
        "name": row.name,
        "key_prefix": row.key_prefix,
        "scopes": row.scopes or [],
        "is_enabled": row.is_enabled,
        "last_used_at": row.last_used_at,
        "expires_at": row.expires_at,
        "created_at": row.created_at,
    }


@router.get("/keys")
def list_api_keys(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(ApiKey).where(ApiKey.agency_id == user.agency_id).order_by(ApiKey.created_at.desc())
    ).all()
    return [_key_out(r) for r in rows]


@router.post("/keys", status_code=status.HTTP_201_CREATED)
def create_api_key(payload: ApiKeyCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    raw_token = f"rno_{secrets.token_urlsafe(32)}"
    row = ApiKey(
        agency_id=user.agency_id,
        name=payload.name.strip(),
        key_hash=_hash_secret(raw_token),
        key_prefix=raw_token[:12],
        scopes=payload.scopes,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {**_key_out(row), "token": raw_token}


@router.patch("/keys/{key_id}")
def update_api_key(
    key_id: uuid.UUID, payload: ApiKeyUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    row = db.scalar(select(ApiKey).where(ApiKey.id == key_id, ApiKey.agency_id == user.agency_id))
    if not row:
        raise HTTPException(status_code=404, detail="API key not found")
    if payload.is_enabled is not None:
        row.is_enabled = payload.is_enabled
    if payload.name is not None:
        row.name = payload.name.strip()
    db.commit()
    db.refresh(row)
    return _key_out(row)


@router.delete("/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_api_key(key_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.scalar(select(ApiKey).where(ApiKey.id == key_id, ApiKey.agency_id == user.agency_id))
    if not row:
        raise HTTPException(status_code=404, detail="API key not found")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Agent Webhooks
# ---------------------------------------------------------------------------

class WebhookCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    url: str = Field(min_length=8, max_length=2000)
    events: list[str] = Field(
        default_factory=lambda: ["message.received", "message.sent", "conversation.opened", "conversation.resolved"]
    )
    secret: str | None = Field(default=None, max_length=256)


class WebhookUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    url: str | None = Field(default=None, min_length=8, max_length=2000)
    events: list[str] | None = None
    is_enabled: bool | None = None


def _hook_out(h: AgentWebhook) -> dict:
    return {
        "id": str(h.id),
        "agent_id": str(h.agent_id),
        "name": h.name,
        "url": h.url,
        "events": h.events or [],
        "secret_hint": h.secret_hint,
        "is_enabled": h.is_enabled,
        "last_triggered_at": h.last_triggered_at,
        "created_at": h.created_at,
    }


def _owned_agent(db: Session, user: User, agent_id: uuid.UUID) -> Agent:
    agent = db.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.agency_id == user.agency_id, Agent.deleted_at.is_(None))
    )
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


@router.get("/agents/{agent_id}/webhooks")
def list_webhooks(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = _owned_agent(db, user, agent_id)
    hooks = db.scalars(
        select(AgentWebhook).where(AgentWebhook.agent_id == agent.id).order_by(AgentWebhook.created_at.desc())
    ).all()
    return [_hook_out(h) for h in hooks]


@router.post("/agents/{agent_id}/webhooks", status_code=status.HTTP_201_CREATED)
def create_webhook(
    agent_id: uuid.UUID,
    payload: WebhookCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    if not payload.url.startswith(("http://", "https://")):
        raise HTTPException(status_code=422, detail="Webhook URL must start with http:// or https://")
    secret_val = (payload.secret or "").strip()
    hook = AgentWebhook(
        agent_id=agent.id,
        agency_id=user.agency_id,
        name=payload.name.strip(),
        url=payload.url.strip(),
        events=payload.events,
        secret_hash=_hash_secret(secret_val) if secret_val else None,
        secret_hint=f"...{secret_val[-4:]}" if len(secret_val) >= 4 else None,
    )
    db.add(hook)
    db.commit()
    db.refresh(hook)
    return _hook_out(hook)


@router.patch("/agents/{agent_id}/webhooks/{webhook_id}")
def update_webhook(
    agent_id: uuid.UUID,
    webhook_id: uuid.UUID,
    payload: WebhookUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    hook = db.scalar(
        select(AgentWebhook).where(AgentWebhook.id == webhook_id, AgentWebhook.agent_id == agent.id)
    )
    if not hook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(hook, k, v)
    db.commit()
    db.refresh(hook)
    return _hook_out(hook)


@router.delete("/agents/{agent_id}/webhooks/{webhook_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_webhook(
    agent_id: uuid.UUID,
    webhook_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    hook = db.scalar(
        select(AgentWebhook).where(AgentWebhook.id == webhook_id, AgentWebhook.agent_id == agent.id)
    )
    if not hook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    db.delete(hook)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/agents/{agent_id}/webhooks/{webhook_id}/test")
async def test_webhook(
    agent_id: uuid.UUID,
    webhook_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = _owned_agent(db, user, agent_id)
    hook = db.scalar(
        select(AgentWebhook).where(AgentWebhook.id == webhook_id, AgentWebhook.agent_id == agent.id)
    )
    if not hook:
        raise HTTPException(status_code=404, detail="Webhook not found")
    delivered = await dispatch_agent_webhooks(
        db,
        agent.id,
        "webhook.test",
        {"message": "Test event from RENO AI", "timestamp": datetime.now(timezone.utc).isoformat()},
    )
    db.commit()
    return {"ok": delivered > 0, "delivered": delivered}


# ---------------------------------------------------------------------------
# API Usage Monitoring
# ---------------------------------------------------------------------------

@router.get("/usage")
def developer_usage(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.execute(
        select(
            func.count(UsageRecord.id),
            func.coalesce(func.sum(UsageRecord.input_tokens), 0),
            func.coalesce(func.sum(UsageRecord.output_tokens), 0),
            func.coalesce(func.sum(UsageRecord.cost_usd), 0),
        ).where(UsageRecord.agency_id == user.agency_id)
    ).one()
    active_keys = db.scalar(
        select(func.count(ApiKey.id)).where(ApiKey.agency_id == user.agency_id, ApiKey.is_enabled.is_(True))
    ) or 0
    active_hooks = db.scalar(
        select(func.count(AgentWebhook.id)).where(AgentWebhook.agency_id == user.agency_id, AgentWebhook.is_enabled.is_(True))
    ) or 0
    return {
        "total_requests": int(row[0] or 0),
        "total_input_tokens": int(row[1] or 0),
        "total_output_tokens": int(row[2] or 0),
        "total_cost_usd": float(row[3] or 0),
        "active_api_keys": int(active_keys),
        "active_webhooks": int(active_hooks),
    }
