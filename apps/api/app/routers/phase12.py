"""Phase 12 Next-Level router: Visual Agent Studio, Build-with-AI Copilot, Unified Customer Timeline, Ask Your Data."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import (
    Agent,
    AgentFlow,
    AgentQA,
    AutonomousTask,
    Booking,
    Client,
    CommerceOrder,
    ConsentEvent,
    Contact,
    Conversation,
    Message,
    UsageRecord,
    User,
    now_utc,
)

router = APIRouter(prefix="/phase12", tags=["phase12"])


class CopilotBriefRequest(BaseModel):
    brief: str = Field(..., min_length=5, max_length=2000)


class StudioSaveRequest(BaseModel):
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)


class AskDataRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)


# ── 49. Build-with-AI Copilot ─────────────────────────────────────────────────


@router.post("/copilot/generate")
def generate_agent_from_brief(
    payload: CopilotBriefRequest,
    user: User = Depends(get_current_user),
):
    brief = payload.brief.strip()
    lowered = brief.lower()

    has_booking = any(k in lowered for k in ("book", "appointment", "clinic", "salon", "reserve", "schedule"))
    has_commerce = any(k in lowered for k in ("shop", "store", "order", "catalog", "price", "ecommerce", "restaurant"))
    languages = [lang for lang in ("English", "Spanish", "Hindi", "Tamil", "Telugu") if lang.lower() in lowered]
    if not languages:
        languages = ["English"]

    name = brief.split(",")[0].split(".")[0][:48].strip().title() or "Business Assistant"
    role_lines = [
        f"You are the official AI assistant for: {brief}.",
        f"Respond clearly in {', '.join(languages)} (matching the customer's language).",
        "Ground every factual answer in approved knowledge sources. If unsure, say so plainly and offer human handoff.",
    ]
    if has_booking:
        role_lines.append("When booking appointments, collect service, date, time, and contact name, and confirm timezone.")
    if has_commerce:
        role_lines.append("Only quote product prices and stock from verified catalog results; confirm items before payment links.")

    starter_qa = [
        {"question": "What services do you offer?", "answer": f"We handle inquiries for: {brief}."},
        {"question": "How can I speak to a human?", "answer": "Ask for a human agent at any time and we will transfer you."},
    ]
    if has_booking:
        starter_qa.append({"question": "How do I book an appointment?", "answer": "Share your preferred date, time, and service."})

    assumptions = [
        f"Languages detected: {', '.join(languages)}",
        f"Booking workflow {'enabled' if has_booking else 'not required'}",
        f"Commerce workflow {'enabled' if has_commerce else 'not required'}",
    ]

    return {
        "name": name,
        "greeting": f"Hello! I can help you with {name.lower()}. How can I assist you today?",
        "system_prompt": "\n".join(role_lines),
        "booking_enabled": has_booking,
        "commerce_enabled": has_commerce,
        "languages": languages,
        "starter_qa": starter_qa,
        "assumptions": assumptions,
    }


# ── 48. Visual Agent Studio ───────────────────────────────────────────────────


def _compile_flow(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> tuple[str, list[str]]:
    warnings: list[str] = []
    node_ids = {str(n.get("id")) for n in nodes if n.get("id")}
    connected = set()
    for e in edges:
        src, dst = str(e.get("source", "")), str(e.get("target", ""))
        if src:
            connected.add(src)
        if dst:
            connected.add(dst)

    orphans = [nid for nid in node_ids if len(node_ids) > 1 and nid not in connected]
    if orphans:
        warnings.append(f"Disconnected node(s): {', '.join(sorted(orphans))}")

    lines = ["# Compiled Visual Flow"]
    for idx, node in enumerate(nodes, start=1):
        ntype = node.get("type", "step")
        label = node.get("label", f"Step {idx}")
        instruction = node.get("instruction", "")
        lines.append(f"{idx}. [{ntype}] {label}: {instruction}".strip())
    return "\n".join(lines), warnings


@router.get("/studio/{agent_id}")
def get_studio_flow(agent_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agent = db.scalar(select(Agent).where(Agent.id == agent_id, Agent.agency_id == user.agency_id))
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    flow = db.scalar(select(AgentFlow).where(AgentFlow.agent_id == agent.id))
    if flow is None:
        default_nodes = [
            {"id": "start", "type": "trigger", "label": "Inbound Message", "instruction": "Greet customer and detect intent"},
            {"id": "rag", "type": "knowledge", "label": "Knowledge Lookup", "instruction": "Answer with verified citations"},
            {"id": "handoff", "type": "handoff", "label": "Human Escalation", "instruction": "Transfer when confidence is low"},
        ]
        default_edges = [
            {"source": "start", "target": "rag"},
            {"source": "rag", "target": "handoff"},
        ]
        compiled, warnings = _compile_flow(default_nodes, default_edges)
        return {
            "agent_id": str(agent.id),
            "nodes": default_nodes,
            "edges": default_edges,
            "compiled_prompt": compiled,
            "warnings": warnings,
            "version": 1,
        }
    return {
        "agent_id": str(agent.id),
        "nodes": flow.nodes,
        "edges": flow.edges,
        "compiled_prompt": flow.compiled_prompt,
        "warnings": flow.warnings,
        "version": flow.version,
    }


@router.post("/studio/{agent_id}")
def save_studio_flow(
    agent_id: uuid.UUID,
    payload: StudioSaveRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agent = db.scalar(select(Agent).where(Agent.id == agent_id, Agent.agency_id == user.agency_id))
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    compiled, warnings = _compile_flow(payload.nodes, payload.edges)
    flow = db.scalar(select(AgentFlow).where(AgentFlow.agent_id == agent.id))
    if flow is None:
        flow = AgentFlow(
            agency_id=user.agency_id,
            agent_id=agent.id,
            nodes=payload.nodes,
            edges=payload.edges,
            compiled_prompt=compiled,
            warnings=warnings,
            version=1,
        )
        db.add(flow)
    else:
        flow.nodes = payload.nodes
        flow.edges = payload.edges
        flow.compiled_prompt = compiled
        flow.warnings = warnings
        flow.version += 1
    db.commit()
    db.refresh(flow)
    return {
        "agent_id": str(agent.id),
        "compiled_prompt": flow.compiled_prompt,
        "warnings": flow.warnings,
        "version": flow.version,
    }


# ── 50. Unified Customer Timeline ─────────────────────────────────────────────


@router.get("/timeline/{contact_id}")
def get_customer_timeline(
    contact_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    contact = db.scalar(
        select(Contact)
        .join(Client, Contact.client_id == Client.id)
        .where(Contact.id == contact_id, Client.agency_id == user.agency_id)
    )
    if contact is None:
        raise HTTPException(status_code=404, detail="Contact not found")

    events: list[dict[str, Any]] = []

    convs = list(
        db.scalars(
            select(Conversation).where(Conversation.agency_id == user.agency_id, Conversation.contact_id == contact.id)
        )
    )
    for c in convs:
        events.append({
            "kind": "conversation",
            "title": f"Conversation on {c.channel} ({c.status})",
            "timestamp": c.created_at.isoformat(),
        })
        msgs = list(db.scalars(select(Message).where(Message.conversation_id == c.id).order_by(Message.created_at.asc()).limit(20)))
        for m in msgs:
            events.append({
                "kind": "message",
                "title": f"{m.role}: {(m.content or '')[:120]}",
                "timestamp": m.created_at.isoformat(),
            })

    bookings = list(
        db.scalars(select(Booking).where(Booking.agency_id == user.agency_id, Booking.contact_id == contact.id))
    )
    for b in bookings:
        events.append({
            "kind": "booking",
            "title": f"Booking: {b.service_name} ({b.status})",
            "timestamp": b.created_at.isoformat(),
        })

    orders = list(
        db.scalars(select(CommerceOrder).where(CommerceOrder.agency_id == user.agency_id, CommerceOrder.contact_id == contact.id))
    )
    for o in orders:
        events.append({
            "kind": "order",
            "title": f"Order: {o.currency} {o.total_amount} ({o.status})",
            "timestamp": o.created_at.isoformat(),
        })

    consents = list(
        db.scalars(select(ConsentEvent).where(ConsentEvent.agency_id == user.agency_id, ConsentEvent.contact_id == contact.id))
    )
    for ce in consents:
        events.append({
            "kind": "consent",
            "title": f"Consent {ce.status} via {ce.source or 'channel'}",
            "timestamp": ce.created_at.isoformat(),
        })

    events.sort(key=lambda e: e["timestamp"], reverse=True)
    return {
        "contact": {
            "id": str(contact.id),
            "name": contact.name,
            "phone": contact.phone,
            "email": contact.email,
            "pipeline_stage": contact.pipeline_stage,
            "consent_status": contact.consent_status,
        },
        "events": events,
    }


# ── 56. Ask Your Data (Natural-Language Analytics) ────────────────────────────


@router.post("/ask-data")
def ask_your_data(
    payload: AskDataRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = payload.question.lower()

    if "cost" in q or "spend" in q or "usage" in q:
        rows = db.execute(
            select(Agent.name, func.coalesce(func.sum(UsageRecord.cost_usd), 0.0))
            .outerjoin(UsageRecord, UsageRecord.agent_id == Agent.id)
            .where(Agent.agency_id == user.agency_id)
            .group_by(Agent.id, Agent.name)
        ).all()
        series = [{"label": name, "value": round(float(val or 0.0), 4)} for name, val in rows]
        total = round(sum(s["value"] for s in series), 4)
        return {
            "answer": f"Total recorded AI spend across {len(series)} agent(s) is ${total}.",
            "metric": "USD",
            "series": series,
        }

    # Default / conversations & resolved chats per agent
    rows = db.execute(
        select(Agent.name, func.count(Conversation.id))
        .outerjoin(Conversation, Conversation.agent_id == Agent.id)
        .where(Agent.agency_id == user.agency_id)
        .group_by(Agent.id, Agent.name)
    ).all()
    series = [{"label": name, "value": int(cnt)} for name, cnt in rows]
    total = sum(s["value"] for s in series)
    return {
        "answer": f"Found {total} conversation(s) across {len(series)} agent(s) in your agency.",
        "metric": "conversations",
        "series": series,
    }


# ── 51. Copilot Inbox for Humans ──────────────────────────────────────────────


class RewriteRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    tone: str = Field(default="concise")


@router.post("/inbox/{conversation_id}/copilot-draft")
def generate_inbox_copilot_draft(
    conversation_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conv = db.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.agency_id == user.agency_id)
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msgs = list(
        db.scalars(
            select(Message).where(Message.conversation_id == conv.id).order_by(Message.created_at.desc()).limit(10)
        )
    )
    msgs.reverse()
    last_user = next((m.content for m in reversed(msgs) if m.role == "user" and m.content), "")

    # Ground against AgentQA if available
    matched_answer = ""
    if conv.agent_id and last_user:
        qas = list(db.scalars(select(AgentQA).where(AgentQA.agent_id == conv.agent_id)))
        words = {w for w in last_user.lower().split() if len(w) > 3}
        best_score = 0
        for qa in qas:
            overlap = sum(1 for w in words if w in qa.question.lower())
            if overlap > best_score:
                best_score = overlap
                matched_answer = qa.answer

    verify_required = not bool(matched_answer)
    if matched_answer:
        primary = matched_answer
    elif last_user:
        primary = f"Thanks for reaching out about \"{last_user[:80]}\". I am checking this for you and will confirm shortly."
    else:
        primary = "Hello, how can I help you today?"

    summary = (
        f"{len(msgs)} recent message(s) on {conv.channel}. "
        + (f"Latest customer message: \"{last_user[:120]}\"" if last_user else "No customer messages yet.")
    )
    alternatives = [
        f"Hi there — {primary}",
        "I have escalated this to a specialist and will update you shortly.",
    ]
    return {
        "summary": summary,
        "primary_draft": primary,
        "alternatives": alternatives,
        "verify_required": verify_required,
    }


@router.post("/inbox/{conversation_id}/rewrite")
def rewrite_inbox_draft(
    conversation_id: uuid.UUID,
    payload: RewriteRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    conv = db.scalar(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.agency_id == user.agency_id)
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    text = payload.text.strip()
    tone = payload.tone.lower()
    if tone == "formal":
        rewritten = f"Thank you for your patience. {text}"
    elif tone == "friendly":
        rewritten = f"Happy to help! {text}"
    else:
        # concise
        rewritten = text[:240].rstrip()
    return {"rewritten": rewritten, "tone": tone}


# ── 52. Autonomous Background Agents ──────────────────────────────────────────


class AutonomousTaskCreate(BaseModel):
    client_id: uuid.UUID
    agent_id: uuid.UUID | None = None
    name: str = Field(..., min_length=1, max_length=180)
    goal_type: str = Field(default="reengage_leads")
    budget_usd: float = Field(default=10.0, ge=0.1)
    require_approval: bool = True


@router.get("/autonomous")
def list_autonomous_tasks(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = list(
        db.scalars(
            select(AutonomousTask)
            .where(AutonomousTask.agency_id == user.agency_id)
            .order_by(AutonomousTask.created_at.desc())
        )
    )
    return [
        {
            "id": str(t.id),
            "client_id": str(t.client_id),
            "name": t.name,
            "goal_type": t.goal_type,
            "budget_usd": t.budget_usd,
            "spent_usd": t.spent_usd,
            "require_approval": t.require_approval,
            "status": t.status,
            "items_processed": t.items_processed,
            "activity_log": t.activity_log,
        }
        for t in rows
    ]


@router.post("/autonomous", status_code=201)
def create_autonomous_task(
    payload: AutonomousTaskCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    client = db.scalar(select(Client).where(Client.id == payload.client_id, Client.agency_id == user.agency_id))
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")
    task = AutonomousTask(
        agency_id=user.agency_id,
        client_id=client.id,
        agent_id=payload.agent_id,
        name=payload.name,
        goal_type=payload.goal_type,
        budget_usd=payload.budget_usd,
        require_approval=payload.require_approval,
        activity_log=[{"at": now_utc().isoformat(), "message": f"Task created ({payload.goal_type})"}],
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return {"id": str(task.id), "status": task.status, "name": task.name}


@router.post("/autonomous/{task_id}/step")
def run_autonomous_step(task_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    task = db.scalar(
        select(AutonomousTask).where(AutonomousTask.id == task_id, AutonomousTask.agency_id == user.agency_id)
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Autonomous task not found")
    if task.status == "killed":
        raise HTTPException(status_code=409, detail="Task has been stopped by kill switch")
    if task.spent_usd >= task.budget_usd:
        task.status = "paused"
        db.commit()
        return {"id": str(task.id), "status": task.status, "reason": "budget_exhausted"}

    step_cost = 0.05
    task.spent_usd = round(task.spent_usd + step_cost, 4)
    task.items_processed += 1
    log = list(task.activity_log or [])
    log.append({"at": now_utc().isoformat(), "message": f"Processed item #{task.items_processed} (${step_cost})"})
    task.activity_log = log[-25:]
    db.commit()
    return {"id": str(task.id), "status": task.status, "items_processed": task.items_processed, "spent_usd": task.spent_usd}


@router.post("/autonomous/{task_id}/kill")
def kill_autonomous_task(task_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    task = db.scalar(
        select(AutonomousTask).where(AutonomousTask.id == task_id, AutonomousTask.agency_id == user.agency_id)
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Autonomous task not found")
    task.status = "killed"
    log = list(task.activity_log or [])
    log.append({"at": now_utc().isoformat(), "message": "Kill switch activated"})
    task.activity_log = log[-25:]
    db.commit()
    return {"id": str(task.id), "status": task.status}


# ── 55. Predictive Insights ───────────────────────────────────────────────────


@router.get("/predictive/{client_id}")
def get_predictive_insights(client_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    client = db.scalar(select(Client).where(Client.id == client_id, Client.agency_id == user.agency_id))
    if client is None:
        raise HTTPException(status_code=404, detail="Client not found")

    contacts = list(
        db.scalars(select(Contact).where(Contact.client_id == client.id).order_by(Contact.updated_at.desc()).limit(30))
    )
    predictions = []
    for c in contacts:
        reasons: list[str] = []
        score = 35
        if c.lead_score and c.lead_score > 0:
            score = min(95, max(15, c.lead_score))
            reasons.append(f"Lead score is {c.lead_score}")
        if c.consent_status == "opted_in":
            score = min(98, score + 15)
            reasons.append("Opted in for messaging")
        elif c.consent_status == "opted_out":
            score = max(5, score - 30)
            reasons.append("Opted out — do not message")
        if c.pipeline_stage in ("qualified", "proposal", "won"):
            score = min(99, score + 20)
            reasons.append(f"Pipeline stage: {c.pipeline_stage}")
        if not reasons:
            reasons.append("Early inquiry — needs discovery")

        risk = "high" if c.consent_status == "opted_out" or score < 30 else "medium" if score < 60 else "low"
        next_action = (
            "Do not send outbound messages"
            if c.consent_status == "opted_out"
            else "Send booking link"
            if score >= 70
            else "Ask one qualifying question"
        )
        predictions.append({
            "contact_id": str(c.id),
            "name": c.name or c.phone or "Contact",
            "conversion_likelihood": score,
            "churn_risk": risk,
            "best_window": "10:00–12:00 local",
            "next_best_action": next_action,
            "reasons": reasons,
        })
    return {"client_id": str(client.id), "predictions": predictions}
