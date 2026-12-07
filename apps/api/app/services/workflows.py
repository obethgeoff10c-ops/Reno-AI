"""Workflow & automation engine with sequential steps and human-in-the-loop approvals."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Agent, Workflow, WorkflowRun
from .ai import chat_completion
from .knowledge import build_system_prompt, retrieve_knowledge
from .providers import resolve_agent_credentials
from .usage import record_usage


async def _run_steps(db: Session, workflow: Workflow, run: WorkflowRun) -> WorkflowRun:
    steps = list(workflow.steps or [])
    logs = list(run.step_logs or [])
    ctx = dict(run.context or {})

    while run.current_step < len(steps):
        idx = run.current_step
        step = steps[idx] if isinstance(steps[idx], dict) else {}
        step_type = step.get("type", "agent_prompt")

        if step_type == "human_approval":
            run.status = "waiting_approval"
            logs.append({"step": idx, "type": "human_approval", "status": "waiting_approval", "prompt": step.get("prompt", "Approval required")})
            run.step_logs = logs
            run.context = ctx
            return run

        if step_type == "agent_prompt":
            agent = db.scalar(select(Agent).where(Agent.id == workflow.agent_id, Agent.deleted_at.is_(None))) if workflow.agent_id else None
            if not agent or not agent.model.strip():
                run.status = "failed"
                logs.append({"step": idx, "type": "agent_prompt", "status": "failed", "error": "Workflow has no active agent with a model."})
                run.step_logs = logs
                return run
            creds = resolve_agent_credentials(db, agent)
            if not creds:
                run.status = "failed"
                logs.append({"step": idx, "type": "agent_prompt", "status": "failed", "error": "No provider key configured for workflow agent."})
                run.step_logs = logs
                return run

            template = str(step.get("prompt") or "{{input}}")
            prompt_text = template.replace("{{input}}", str(ctx.get("input", ""))).replace("{{last_output}}", str(ctx.get("last_output", "")))
            knowledge = await retrieve_knowledge(db, agent, prompt_text)
            system_prompt = build_system_prompt(agent, knowledge.text)
            base_url, api_key = creds
            completion = await chat_completion(
                base_url,
                api_key,
                agent.model.strip(),
                [{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt_text}],
                temperature=agent.temperature,
                max_tokens=agent.max_tokens,
            )
            record_usage(db, agent.agency_id, agent.id, agent.provider, agent.model.strip(), completion, purpose="workflow")
            ctx["last_output"] = completion.text
            logs.append({"step": idx, "type": "agent_prompt", "status": "completed", "output": completion.text})
        else:
            logs.append({"step": idx, "type": step_type, "status": "skipped"})

        run.current_step = idx + 1

    run.status = "completed"
    run.context = ctx
    run.step_logs = logs
    return run


async def start_workflow_run(db: Session, workflow: Workflow, input_text: str = "") -> WorkflowRun:
    run = WorkflowRun(
        workflow_id=workflow.id,
        status="running",
        current_step=0,
        context={"input": input_text, "last_output": ""},
        step_logs=[],
    )
    db.add(run)
    db.flush()
    return await _run_steps(db, workflow, run)


async def resolve_approval(db: Session, workflow: Workflow, run: WorkflowRun, approved: bool, note: str = "") -> WorkflowRun:
    logs = list(run.step_logs or [])
    if not approved:
        run.status = "rejected"
        logs.append({"step": run.current_step, "type": "human_approval", "status": "rejected", "note": note})
        run.step_logs = logs
        return run

    logs.append({"step": run.current_step, "type": "human_approval", "status": "approved", "note": note})
    run.step_logs = logs
    run.current_step += 1
    run.status = "running"
    return await _run_steps(db, workflow, run)
