"""Multi-agent orchestration: expose specialist agents as callable delegate tools."""

import re
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Agent, AgentDelegate
from .ai import chat_completion
from .knowledge import build_system_prompt, retrieve_knowledge
from .providers import resolve_agent_credentials
from .tools.specs import ToolSpec
from .usage import record_usage


def _safe_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9_]+", "_", name.strip().lower()).strip("_")
    return slug[:36] or "specialist"


def build_delegate_specs(db: Session, supervisor: Agent) -> list[ToolSpec]:
    """Return one ToolSpec per specialist delegate linked to ``supervisor``."""
    links = list(
        db.scalars(select(AgentDelegate).where(AgentDelegate.agent_id == supervisor.id)).all()
    )
    if not links:
        return []

    specs: list[ToolSpec] = []
    for link in links:
        target = db.scalar(
            select(Agent).where(
                Agent.id == link.target_agent_id,
                Agent.agency_id == supervisor.agency_id,
                Agent.deleted_at.is_(None),
            )
        )
        if not target or not target.model.strip():
            continue

        tool_name = f"delegate_{_safe_slug(link.name)}"

        async def _handler(args: dict, _target: Agent = target) -> tuple[str, bool]:
            task = str(args.get("task") or "").strip()
            if not task:
                return "Error: 'task' is required when delegating to a specialist.", True
            creds = resolve_agent_credentials(db, _target)
            if not creds:
                return f"Error: specialist '{_target.name}' has no provider key configured.", True
            base_url, api_key = creds
            knowledge = await retrieve_knowledge(db, _target, task)
            system_prompt = build_system_prompt(_target, knowledge.text)
            completion = await chat_completion(
                base_url,
                api_key,
                _target.model.strip(),
                [{"role": "system", "content": system_prompt}, {"role": "user", "content": task}],
                temperature=_target.temperature,
                max_tokens=_target.max_tokens,
            )
            record_usage(
                db,
                _target.agency_id,
                _target.id,
                _target.provider,
                _target.model.strip(),
                completion,
                purpose="delegate",
            )
            return completion.text or "(empty specialist response)", False

        specs.append(
            ToolSpec(
                name=tool_name,
                description=link.description or f"Delegate a specialized task to {target.name}.",
                parameters={
                    "type": "object",
                    "properties": {
                        "task": {
                            "type": "string",
                            "description": "Clear description of the question or task for the specialist agent.",
                        }
                    },
                    "required": ["task"],
                },
                handler=_handler,
            )
        )
    return specs
