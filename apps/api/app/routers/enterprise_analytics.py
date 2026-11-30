"""Enterprise Analytics & AI Insights (Measured DB Telemetry vs AI Estimates)."""

import csv
import io
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import (
    Agent,
    BillingInvoice,
    Client,
    Contact,
    Conversation,
    Message,
    UsageRecord,
    User,
    WorkflowRun,
    now_utc,
)

router = APIRouter(prefix="/analytics", tags=["Enterprise Analytics"])


def _period_window(days: int, start_date: str | None, end_date: str | None):
    now = now_utc()
    if start_date and end_date:
        s = datetime.fromisoformat(start_date).replace(tzinfo=timezone.utc)
        e = datetime.fromisoformat(end_date).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
    else:
        e = now
        s = now - timedelta(days=days)
    span = max(timedelta(days=1), e - s)
    prev_s = s - span
    prev_e = s
    return s, e, prev_s, prev_e


@router.get("/overview")
def analytics_overview(
    days: int = Query(default=30, ge=1, le=365),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    client_id: uuid.UUID | None = Query(default=None),
    agent_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agency_id = user.agency_id
    s, e, prev_s, prev_e = _period_window(days, start_date, end_date)

    # Agents
    agent_q = select(Agent).where(Agent.agency_id == agency_id, Agent.deleted_at.is_(None))
    if client_id:
        agent_q = agent_q.where(Agent.client_id == client_id)
    if agent_id:
        agent_q = agent_q.where(Agent.id == agent_id)
    agents = db.scalars(agent_q).all()
    total_agents = len(agents)
    active_agents = sum(1 for a in agents if a.is_active)

    def _conv_count(since: datetime, until: datetime) -> int:
        q = select(func.count(Conversation.id)).where(
            Conversation.agency_id == agency_id,
            Conversation.created_at >= since,
            Conversation.created_at <= until,
        )
        if client_id:
            q = q.where(Conversation.client_id == client_id)
        if agent_id:
            q = q.where(Conversation.agent_id == agent_id)
        return db.scalar(q) or 0

    def _msg_counts(since: datetime, until: datetime) -> tuple[int, int]:
        base = (
            select(Message.role, func.count(Message.id))
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.agency_id == agency_id, Message.created_at >= since, Message.created_at <= until)
        )
        if client_id:
            base = base.where(Conversation.client_id == client_id)
        if agent_id:
            base = base.where(Conversation.agent_id == agent_id)
        rows = db.execute(base.group_by(Message.role)).all()
        inbound = sum(c for r, c in rows if r == "user")
        outbound = sum(c for r, c in rows if r in ("assistant", "operator"))
        return inbound, outbound

    def _usage_stats(since: datetime, until: datetime) -> tuple[int, float]:
        q = select(
            func.coalesce(func.sum(UsageRecord.total_tokens), 0),
            func.coalesce(func.sum(UsageRecord.cost_usd), 0),
        ).where(UsageRecord.agency_id == agency_id, UsageRecord.created_at >= since, UsageRecord.created_at <= until)
        if agent_id:
            q = q.where(UsageRecord.agent_id == agent_id)
        row = db.execute(q).one()
        return int(row[0] or 0), round(float(row[1] or 0), 4)

    convs_curr = _conv_count(s, e)
    convs_prev = _conv_count(prev_s, prev_e)
    msg_in, msg_out = _msg_counts(s, e)
    prev_in, prev_out = _msg_counts(prev_s, prev_e)
    tokens_curr, cost_curr = _usage_stats(s, e)
    tokens_prev, cost_prev = _usage_stats(prev_s, prev_e)

    total_customers = db.scalar(select(func.count(Contact.id)).where(Contact.agency_id == agency_id)) or 0
    wf_total = db.scalar(select(func.count(WorkflowRun.id)).where(WorkflowRun.agency_id == agency_id, WorkflowRun.started_at >= s)) or 0
    wf_failed = db.scalar(
        select(func.count(WorkflowRun.id)).where(
            WorkflowRun.agency_id == agency_id, WorkflowRun.status == "failed", WorkflowRun.started_at >= s
        )
    ) or 0

    # Channel performance
    ch_rows = db.execute(
        select(Conversation.channel, func.count(Conversation.id))
        .where(Conversation.agency_id == agency_id, Conversation.created_at >= s, Conversation.created_at <= e)
        .group_by(Conversation.channel)
    ).all()

    # Model usage & cost breakdown
    model_rows = db.execute(
        select(
            UsageRecord.model,
            func.coalesce(func.sum(UsageRecord.total_tokens), 0),
            func.coalesce(func.sum(UsageRecord.cost_usd), 0),
            func.count(UsageRecord.id),
        )
        .where(UsageRecord.agency_id == agency_id, UsageRecord.created_at >= s, UsageRecord.created_at <= e)
        .group_by(UsageRecord.model)
    ).all()

    # Daily trend
    day_expr = func.date(Conversation.created_at)
    daily_conv = dict(
        db.execute(
            select(day_expr, func.count(Conversation.id))
            .where(Conversation.agency_id == agency_id, Conversation.created_at >= s, Conversation.created_at <= e)
            .group_by(day_expr)
        ).all()
    )
    num_days = max(1, (e.date() - s.date()).days + 1)
    daily_series = [
        {"date": (s.date() + timedelta(days=i)).isoformat(), "conversations": int(daily_conv.get(s.date() + timedelta(days=i), 0))}
        for i in range(min(num_days, 90))
    ]

    # Revenue / paid invoices
    revenue_cents = db.scalar(
        select(func.coalesce(func.sum(BillingInvoice.amount_cents), 0)).where(
            BillingInvoice.agency_id == agency_id, BillingInvoice.status == "paid", BillingInvoice.created_at >= s
        )
    ) or 0

    # Client-level breakdown
    client_rows = db.execute(
        select(Client.id, Client.name, func.count(Conversation.id))
        .outerjoin(Conversation, (Conversation.client_id == Client.id) & (Conversation.created_at >= s))
        .where(Client.agency_id == agency_id)
        .group_by(Client.id, Client.name)
    ).all()

    return {
        "period": {"start": s.isoformat(), "end": e.isoformat()},
        "kpis": {
            "total_agents": total_agents,
            "active_agents": active_agents,
            "inactive_agents": total_agents - active_agents,
            "conversations": {"current": convs_curr, "previous": convs_prev},
            "messages_received": {"current": msg_in, "previous": prev_in},
            "messages_sent": {"current": msg_out, "previous": prev_out},
            "total_customers": total_customers,
            "tokens": {"current": tokens_curr, "previous": tokens_prev},
            "ai_cost_usd": {"current": cost_curr, "previous": cost_prev},
            "workflows_total": wf_total,
            "workflows_failed": wf_failed,
            "revenue_cents": int(revenue_cents),
        },
        "channels": [{"channel": ch or "unknown", "conversations": c} for ch, c in ch_rows],
        "models": [
            {"model": m or "unknown", "tokens": int(tok), "cost_usd": round(float(cost), 4), "calls": int(cnt)}
            for m, tok, cost, cnt in model_rows
        ],
        "daily_series": daily_series,
        "clients": [{"id": str(cid), "name": cname, "conversations": int(cnt)} for cid, cname, cnt in client_rows],
    }


@router.get("/ai-insights")
def ai_analytics_insights(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return measured operational quality metrics clearly separated from heuristic/AI estimates."""
    agency_id = user.agency_id
    since = now_utc() - timedelta(days=days)

    total_convs = db.scalar(
        select(func.count(Conversation.id)).where(Conversation.agency_id == agency_id, Conversation.created_at >= since)
    ) or 0
    unresolved_convs = db.scalar(
        select(func.count(Conversation.id)).where(
            Conversation.agency_id == agency_id,
            Conversation.created_at >= since,
            Conversation.status != "resolved",
        )
    ) or 0
    escalated_convs = db.scalar(
        select(func.count(Conversation.id)).where(
            Conversation.agency_id == agency_id,
            Conversation.created_at >= since,
            Conversation.mode == "human",
        )
    ) or 0

    wf_total = db.scalar(select(func.count(WorkflowRun.id)).where(WorkflowRun.agency_id == agency_id, WorkflowRun.started_at >= since)) or 0
    wf_ok = db.scalar(
        select(func.count(WorkflowRun.id)).where(
            WorkflowRun.agency_id == agency_id, WorkflowRun.status == "completed", WorkflowRun.started_at >= since
        )
    ) or 0

    resolution_rate = round(((total_convs - unresolved_convs) / total_convs) * 100, 1) if total_convs else 100.0
    wf_success_rate = round((wf_ok / wf_total) * 100, 1) if wf_total else 100.0

    # Estimated monthly projection based on measured run-rate
    tokens_30 = db.scalar(
        select(func.coalesce(func.sum(UsageRecord.total_tokens), 0)).where(
            UsageRecord.agency_id == agency_id, UsageRecord.created_at >= since
        )
    ) or 0
    cost_30 = float(
        db.scalar(
            select(func.coalesce(func.sum(UsageRecord.cost_usd), 0)).where(
                UsageRecord.agency_id == agency_id, UsageRecord.created_at >= since
            )
        )
        or 0
    )
    daily_factor = 30.0 / max(1, days)

    recommendations = []
    if unresolved_convs > 0:
        recommendations.append({
            "source": "measured_insight",
            "title": "Review unresolved conversations",
            "detail": f"{unresolved_convs} conversations in the last {days} days remain unresolved. Adding FAQ chunks to your agent knowledge base can improve resolution rate.",
        })
    if escalated_convs > 0 and total_convs > 0 and (escalated_convs / total_convs) > 0.25:
        recommendations.append({
            "source": "measured_insight",
            "title": "High human handoff rate",
            "detail": f"{round((escalated_convs / total_convs) * 100, 1)}% of conversations escalated to a human operator.",
        })
    if wf_total > 0 and wf_success_rate < 90:
        recommendations.append({
            "source": "measured_insight",
            "title": "Workflow reliability below 90%",
            "detail": f"Workflow success rate is {wf_success_rate}%. Inspect failed workflow runs in Automation Workflows.",
        })
    if not recommendations:
        recommendations.append({
            "source": "ai_estimate",
            "title": "Healthy operational baseline",
            "detail": "Resolution and workflow success rates are strong. Consider enabling automated follow-ups to boost lead conversion.",
        })

    return {
        "measured": {
            "source": "measured",
            "total_conversations": total_convs,
            "unresolved_conversations": unresolved_convs,
            "human_escalations": escalated_convs,
            "resolution_rate_percent": resolution_rate,
            "workflow_success_rate_percent": wf_success_rate,
            "tokens_consumed": int(tokens_30),
            "cost_usd": round(cost_30, 4),
        },
        "estimates": {
            "source": "ai_estimate",
            "projected_monthly_tokens": int(tokens_30 * daily_factor),
            "projected_monthly_cost_usd": round(cost_30 * daily_factor, 4),
            "estimated_performance_score": min(100, max(40, round((resolution_rate * 0.6) + (wf_success_rate * 0.4), 1))),
        },
        "recommendations": recommendations,
    }


@router.get("/export.csv")
def export_analytics_csv(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    data = analytics_overview(days=days, start_date=None, end_date=None, client_id=None, agent_id=None, db=db, user=user)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Conversations"])
    for row in data["daily_series"]:
        writer.writerow([row["date"], row["conversations"]])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=renoai-analytics-{days}d.csv"},
    )
