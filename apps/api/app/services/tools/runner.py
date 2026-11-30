"""Single entry point for generating an agent reply, with or without tools.

Drop-in replacement for chat_completion at the chat call sites: same error
semantics (HTTPException 502 on provider failure), same Completion result —
plus tool_calls metadata when tools ran, automatic model fallback,
human-in-the-loop tool approvals, and agent-to-agent delegation.
"""

import asyncio
import logging
import time
import uuid

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import Agent, AgentApproval, AgentTask, AgentTool
from ..ai import Completion, chat_completion
from ..providers import resolve_provider_credentials
from .loop import tool_loop
from .specs import ToolSpec, build_tool_specs

logger = logging.getLogger(__name__)

# Injected whenever the agent has tools: a failing tool must never be papered
# over with the model's own knowledge.
TOOL_FAILURE_RULE = (
    "Tool usage rules: when the user's request depends on a tool and the tool call fails or returns an error, "
    "do not answer from memory and do not invent data. Tell the user that the information or action is not "
    "available right now and that they can try again later."
)


def _with_tool_rules(messages: list[dict]) -> list[dict]:
    amended = list(messages)
    for index, message in enumerate(amended):
        if message["role"] == "system":
            amended[index] = {**message, "content": f"{message['content']}\n\n{TOOL_FAILURE_RULE}"}
            return amended
    return [{"role": "system", "content": TOOL_FAILURE_RULE}, *amended]


def _wrap_approval_gates(db: Session, agent: Agent, specs: list[ToolSpec]) -> list[ToolSpec]:
    """Intercept tool calls listed in agent.approval_required_tools and queue them
    for human approval instead of executing immediately."""
    required = set(agent.approval_required_tools or [])
    if not required:
        return specs
    wrapped: list[ToolSpec] = []
    for spec in specs:
        if spec.name not in required:
            wrapped.append(spec)
            continue

        def _make_gate(tool_name: str):
            def _gate_handler(args: dict) -> tuple[str, bool]:
                approval = AgentApproval(
                    agent_id=agent.id,
                    agency_id=agent.agency_id,
                    tool_name=tool_name,
                    arguments=args if isinstance(args, dict) else {},
                    status="pending",
                )
                db.add(approval)
                db.flush()
                return (
                    f"Action '{tool_name}' requires human approval before execution. "
                    f"Approval request {approval.id} has been queued for an operator.",
                    False,
                )

            return _gate_handler

        wrapped.append(
            ToolSpec(
                name=spec.name,
                description=f"{spec.description} (Requires human approval before execution)",
                input_schema=spec.input_schema,
                tool=spec.tool,
                handler=_make_gate(spec.name),
            )
        )
    return wrapped


def _build_handoff_spec(db: Session, agent: Agent) -> ToolSpec | None:
    """Expose a delegate_to_agent tool when the agent has authorized peer agents."""
    raw_ids = [str(x) for x in (agent.handoff_agent_ids or []) if x]
    if not raw_ids:
        return None
    valid_uuids: list[uuid.UUID] = []
    for raw in raw_ids:
        try:
            valid_uuids.append(uuid.UUID(raw))
        except ValueError:
            continue
    if not valid_uuids:
        return None
    peers = db.scalars(
        select(Agent).where(
            Agent.id.in_(valid_uuids),
            Agent.agency_id == agent.agency_id,
            Agent.deleted_at.is_(None),
        )
    ).all()
    if not peers:
        return None
    peer_map = {str(p.id): p for p in peers}
    peer_desc = ", ".join(f"{p.name} (id={p.id}, role={p.role or 'general'})" for p in peers)

    def _delegate_handler(args: dict) -> tuple[str, bool]:
        target_id = str(args.get("target_agent_id") or "").strip()
        task_text = str(args.get("task") or "").strip()
        peer = peer_map.get(target_id)
        if peer is None:
            return f"Unknown or unauthorized target_agent_id '{target_id}'. Available: {peer_desc}", True
        if not task_text:
            return "Task description is required for delegation.", True
        creds = resolve_provider_credentials(db, peer.agency_id, peer.provider)
        if creds is None:
            return f"Peer agent '{peer.name}' has no configured AI provider credentials.", True
        task_row = AgentTask(
            agent_id=agent.id,
            agency_id=agent.agency_id,
            target_agent_id=peer.id,
            title=f"Handoff to {peer.name}",
            input_text=task_text,
            status="running",
            steps=[{"step": "delegated", "target": peer.name}],
        )
        db.add(task_row)
        db.flush()
        try:
            coro = chat_completion(
                peer.provider,
                creds[0],
                creds[1],
                peer.model,
                [
                    {"role": "system", "content": peer.system_prompt or f"You are {peer.name}."},
                    {"role": "user", "content": task_text},
                ],
                temperature=peer.temperature,
                max_tokens=peer.max_tokens,
            )
            loop = asyncio.get_running_loop()
            # Run inside a fresh thread when already in an event loop.
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                comp = pool.submit(asyncio.run, coro).result(timeout=60)
            task_row.output_text = comp.text
            task_row.status = "completed"
            task_row.tokens_used = comp.input_tokens + comp.output_tokens
            task_row.cost_usd = comp.cost_usd
            db.flush()
            return f"[{peer.name}]: {comp.text}", False
        except Exception as exc:
            task_row.status = "failed"
            task_row.error = str(exc)[:500]
            db.flush()
            return f"Delegation to '{peer.name}' failed: {exc}", True

    return ToolSpec(
        name="delegate_to_agent",
        description=f"Delegate a specialized subtask to another agent in the workspace. Available agents: {peer_desc}",
        input_schema={
            "type": "object",
            "properties": {
                "target_agent_id": {"type": "string", "description": "UUID of the target agent"},
                "task": {"type": "string", "description": "Clear instruction or question for the peer agent"},
            },
            "required": ["target_agent_id", "task"],
        },
        tool=None,
        handler=_delegate_handler,
    )


async def _execute_once(
    provider: str,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict],
    specs: list[ToolSpec],
    temperature: float | None,
    max_tokens: int | None,
) -> Completion:
    if not specs:
        return await chat_completion(
            provider, base_url, api_key, model, messages, temperature=temperature, max_tokens=max_tokens
        )
    amended = _with_tool_rules(messages)
    try:
        return await tool_loop(base_url, api_key, model, amended, specs, temperature, max_tokens)
    except HTTPException:
        raise
    except (httpx.HTTPError, KeyError, ValueError, IndexError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not get a valid response from the AI provider. Check the API key and the model.",
        ) from exc


async def run_completion(
    db: Session,
    agent: Agent,
    base_url: str,
    api_key: str,
    messages: list[dict],
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
    extra_specs: list | None = None,
    model: str | None = None,
) -> Completion:
    """``model`` overrides the agent's for this completion (a phone line thinks
    with a lighter one than the chat)."""
    primary_model = (model or agent.model).strip()
    rows = db.scalars(select(AgentTool).where(AgentTool.agent_id == agent.id, AgentTool.enabled.is_(True))).all()
    specs = build_tool_specs(list(rows)) + list(extra_specs or [])
    handoff_spec = _build_handoff_spec(db, agent)
    if handoff_spec is not None:
        specs.append(handoff_spec)
    specs = _wrap_approval_gates(db, agent, specs)

    started = time.perf_counter()
    try:
        completion = await _execute_once(
            agent.provider, base_url, api_key, primary_model, messages, specs, temperature, max_tokens
        )
    except HTTPException as primary_exc:
        fb_provider = (getattr(agent, "fallback_provider", "") or "").strip()
        fb_model = (getattr(agent, "fallback_model", "") or "").strip()
        if not fb_provider or not fb_model or primary_exc.status_code < 500:
            raise
        fb_creds = resolve_provider_credentials(db, agent.agency_id, fb_provider)
        if fb_creds is None:
            raise
        logger.warning(
            "Primary model %s/%s failed (%s); falling back to %s/%s",
            agent.provider,
            primary_model,
            primary_exc.detail,
            fb_provider,
            fb_model,
        )
        completion = await _execute_once(
            fb_provider, fb_creds[0], fb_creds[1], fb_model, messages, specs, temperature, max_tokens
        )
        if not completion.served_by:
            completion.served_by = f"fallback:{fb_provider}/{fb_model}"

    completion.duration_ms = int((time.perf_counter() - started) * 1000)
    return completion
