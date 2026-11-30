"""Enterprise Visual Automation Workflow execution engine."""

import asyncio
import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Agent, AutomationWorkflow, WorkflowRun
from .audit import push_notification
from .providers import resolve_agent_credentials
from .tools.runner import run_completion


async def execute_workflow(
    db: Session,
    workflow: AutomationWorkflow,
    trigger_payload: dict | None = None,
) -> WorkflowRun:
    """Execute an AutomationWorkflow graph node-by-node and persist logs in WorkflowRun."""
    run = WorkflowRun(
        workflow_id=workflow.id,
        agency_id=workflow.agency_id,
        status="running",
        trigger_payload=trigger_payload or {},
        logs=[],
    )
    db.add(run)
    db.flush()

    graph = workflow.graph or {}
    nodes = graph.get("nodes") or []
    logs: list[dict] = []
    ctx: dict = dict(trigger_payload or {})

    try:
        for node in nodes:
            ntype = node.get("type", "trigger")
            label = node.get("label", ntype)
            cfg = node.get("config") or {}
            step_log: dict = {"node_id": node.get("id"), "type": ntype, "label": label, "status": "ok"}

            if ntype == "delay":
                seconds = min(5, max(0, int(cfg.get("seconds") or 0)))
                if seconds:
                    await asyncio.sleep(seconds)
                step_log["detail"] = f"Delayed {seconds}s"

            elif ntype == "transform":
                template = str(cfg.get("template") or "")
                if template:
                    ctx["transformed"] = template.format_map({k: str(v) for k, v in ctx.items()})
                step_log["detail"] = "Transformed payload"

            elif ntype == "condition":
                field = str(cfg.get("field") or "")
                expected = str(cfg.get("equals") or "")
                matched = str(ctx.get(field, "")) == expected if field else True
                ctx["condition_matched"] = matched
                step_log["detail"] = f"Condition matched={matched}"
                if not matched and cfg.get("stop_on_false"):
                    logs.append(step_log)
                    break

            elif ntype == "api_request":
                url = str(cfg.get("url") or "").strip()
                method = str(cfg.get("method") or "POST").upper()
                if url.startswith(("http://", "https://")):
                    async with httpx.AsyncClient(timeout=15) as client:
                        resp = await client.request(method, url, json=ctx)
                    step_log["detail"] = f"HTTP {resp.status_code}"
                    if resp.status_code >= 400:
                        raise RuntimeError(f"API request node '{label}' failed with HTTP {resp.status_code}")

            elif ntype == "ai_agent":
                agent_id_raw = str(cfg.get("agent_id") or "")
                prompt_text = str(cfg.get("prompt") or ctx.get("message") or "Process workflow input")
                if agent_id_raw:
                    agent = db.scalar(
                        select(Agent).where(Agent.id == uuid.UUID(agent_id_raw), Agent.agency_id == workflow.agency_id)
                    )
                    if agent:
                        creds = resolve_agent_credentials(db, agent)
                        if creds:
                            comp = await run_completion(
                                db,
                                agent,
                                creds[0],
                                creds[1],
                                [
                                    {"role": "system", "content": agent.system_prompt or f"You are {agent.name}."},
                                    {"role": "user", "content": prompt_text},
                                ],
                            )
                            ctx["ai_reply"] = comp.text
                            step_log["detail"] = f"Agent {agent.name} replied ({comp.output_tokens} tok)"

            elif ntype == "notification":
                title = str(cfg.get("title") or f"Workflow: {workflow.name}")
                push_notification(db, workflow.agency_id, "workflow", title, str(ctx.get("ai_reply") or ""), link="/workflows")
                step_log["detail"] = "Notification dispatched"

            elif ntype == "approval":
                step_log["detail"] = "Approval checkpoint recorded"

            logs.append(step_log)

        run.logs = logs
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
    except Exception as exc:
        run.logs = logs
        run.status = "failed"
        run.error = str(exc)[:1000]
        run.completed_at = datetime.now(timezone.utc)
        push_notification(
            db,
            workflow.agency_id,
            "workflow_failure",
            f"Workflow failed: {workflow.name}",
            str(exc)[:500],
            link="/workflows",
        )

    db.commit()
    db.refresh(run)
    return run
