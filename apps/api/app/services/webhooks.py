"""Outbound agent webhook dispatcher with optional HMAC-SHA256 signing."""

import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AgentWebhook

logger = logging.getLogger(__name__)


async def dispatch_agent_webhooks(
    db: Session,
    agent_id,
    event: str,
    payload: dict,
    *,
    secret_override: str | None = None,
) -> int:
    """Send an event payload to all enabled webhooks subscribed to ``event``."""
    hooks = db.scalars(
        select(AgentWebhook).where(
            AgentWebhook.agent_id == agent_id,
            AgentWebhook.is_enabled.is_(True),
        )
    ).all()
    if not hooks:
        return 0

    body = json.dumps(
        {
            "event": event,
            "agent_id": str(agent_id),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": payload,
        },
        default=str,
    ).encode("utf-8")

    delivered = 0
    async with httpx.AsyncClient(timeout=10) as client:
        for hook in hooks:
            subscribed = hook.events or []
            if subscribed and event not in subscribed and "*" not in subscribed:
                continue
            headers = {"Content-Type": "application/json", "X-Reno-Event": event}
            if secret_override:
                sig = hmac.new(secret_override.encode("utf-8"), body, hashlib.sha256).hexdigest()
                headers["X-Reno-Signature"] = f"sha256={sig}"
            elif hook.secret_hash:
                sig = hmac.new(hook.secret_hash.encode("utf-8"), body, hashlib.sha256).hexdigest()
                headers["X-Reno-Signature"] = f"sha256={sig}"
            try:
                resp = await client.post(hook.url, content=body, headers=headers)
                if resp.status_code < 400:
                    delivered += 1
                hook.last_triggered_at = datetime.now(timezone.utc)
            except httpx.HTTPError as exc:
                logger.warning("Webhook %s (%s) delivery failed: %s", hook.id, hook.url, exc)
    db.flush()
    return delivered
