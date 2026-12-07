"""Bolna AI voice agent API endpoints.

Mounted under /api — authenticated routes require a valid session.
The public webhook route is unauthenticated but rate-limited.

Route structure:
  GET  /bolna/account                   — Bolna API key status
  POST /bolna/account/validate          — test a key without saving
  PUT  /bolna/account                   — save Bolna API key
  DEL  /bolna/account                   — remove Bolna API key

  GET  /bolna/agents/{agent_id}         — get Bolna config for a Reno agent
  POST /bolna/agents/{agent_id}         — create/sync Bolna config
  PUT  /bolna/agents/{agent_id}         — update + sync
  DEL  /bolna/agents/{agent_id}         — delete (removes from Bolna cloud)

  POST /bolna/agents/{id}/call          — single outbound call
  GET  /bolna/calls                     — call history (agency-wide or per agent)
  GET  /bolna/agents/{id}/calls         — call history for one Bolna agent

  POST /bolna/agents/{id}/campaigns     — create campaign (multipart CSV)
  GET  /bolna/campaigns                 — list campaigns
  GET  /bolna/campaigns/{id}            — get campaign
  PUT  /bolna/campaigns/{id}/pause      — pause
  PUT  /bolna/campaigns/{id}/resume     — resume

  POST /public/bolna/webhook            — Bolna call-status webhook (public)

All agency-scoped queries filter by authenticated user's agency_id.
"""

import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, BolnaAgent, BolnaCampaign, User, now_utc
from ..ratelimit import phone_call_rate_limit
from ..schemas_bolna import (
    BolnaAccountIn,
    BolnaAccountOut,
    BolnaAccountTest,
    BolnaAgentCreate,
    BolnaAgentOut,
    BolnaAgentUpdate,
    BolnaCallOut,
    BolnaCallRequest,
    BolnaCampaignCreate,
    BolnaCampaignOut,
    BolnaWebhookIn,
)
from ..services import bolna_calls
from ..services.telephony.bolna import BolnaError, validate_key

log = logging.getLogger(__name__)

router = APIRouter(prefix="/bolna", tags=["Bolna voice agents"])
public_router = APIRouter(prefix="/public/bolna", tags=["Bolna voice agents"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _setup_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


def _get_reno_agent(db: Session, user: User, agent_id: uuid.UUID) -> Agent:
    agent = db.scalar(
        select(Agent).where(Agent.id == agent_id, Agent.agency_id == user.agency_id)
    )
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    if agent.kind != "voice":
        raise HTTPException(status_code=400, detail="Only voice agents can use Bolna.")
    return agent


def _get_bolna_agent(db: Session, user: User, agent_id: uuid.UUID) -> BolnaAgent:
    ba = bolna_calls.get_bolna_agent(db, user.agency_id, agent_id)
    if not ba:
        raise HTTPException(status_code=404, detail="No Bolna configuration found for this agent. Create one first.")
    return ba


def _get_campaign(db: Session, user: User, campaign_id: uuid.UUID) -> BolnaCampaign:
    c = db.scalar(
        select(BolnaCampaign).where(BolnaCampaign.id == campaign_id, BolnaCampaign.agency_id == user.agency_id)
    )
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    return c


def _bolna_agent_out(ba: BolnaAgent) -> BolnaAgentOut:
    return BolnaAgentOut(
        id=ba.id,
        agent_id=ba.agent_id,
        bolna_agent_id=ba.bolna_agent_id,
        name=ba.name,
        language=ba.language,
        telephony_provider=ba.telephony_provider or "vobiz",
        stt_provider=ba.stt_provider,
        stt_model=ba.stt_model,
        tts_provider=ba.tts_provider,
        tts_model=ba.tts_model,
        tts_voice=ba.tts_voice or "",
        llm_provider=ba.llm_provider,
        llm_model=ba.llm_model,
        temperature=ba.temperature,
        max_tokens=ba.max_tokens,
        welcome_message=ba.welcome_message or "",
        inbound_enabled=ba.inbound_enabled,
        inbound_phone_number=ba.inbound_phone_number,
        call_timeout_seconds=ba.call_timeout_seconds,
        transfer_number=ba.transfer_number,
        transfer_message=ba.transfer_message or "",
        last_error=ba.last_error,
        created_at=ba.created_at,
        updated_at=ba.updated_at,
    )


def _campaign_out(c: BolnaCampaign) -> BolnaCampaignOut:
    return BolnaCampaignOut(
        id=c.id,
        bolna_agent_db_id=c.bolna_agent_db_id,
        name=c.name,
        status=c.status,
        total_calls=c.total_calls,
        success_count=c.success_count,
        fail_count=c.fail_count,
        calling_hours_start=c.calling_hours_start,
        calling_hours_end=c.calling_hours_end,
        from_phone_number=c.from_phone_number,
        scheduled_at=c.scheduled_at,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


# ---------------------------------------------------------------------------
# Account management
# ---------------------------------------------------------------------------


@router.get("/account", response_model=BolnaAccountOut)
def get_account(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return bolna_calls.account_out(db, user.agency_id)


@router.post("/account/validate", response_model=BolnaAccountTest)
async def validate_account(payload: BolnaAccountIn, user: User = Depends(get_current_user)):
    try:
        secret = bolna_calls.clean_secret({"api_key": payload.api_key})
        message = await validate_key(secret["api_key"])
        return BolnaAccountTest(ok=True, message=message)
    except (bolna_calls.BolnaSetupError, BolnaError) as exc:
        return BolnaAccountTest(ok=False, message=str(exc))


@router.put("/account", response_model=BolnaAccountOut)
async def save_account(
    payload: BolnaAccountIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Validate the API key then store it encrypted. A bad key never replaces a good one."""
    try:
        secret = bolna_calls.clean_secret({"api_key": payload.api_key})
        await validate_key(secret["api_key"])
    except (bolna_calls.BolnaSetupError, BolnaError) as exc:
        raise _setup_error(exc) from exc
    bolna_calls.store_account(db, user.agency_id, secret)
    db.commit()
    return bolna_calls.account_out(db, user.agency_id)


@router.delete("/account", status_code=204)
def remove_account(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    account = bolna_calls.get_account(db, user.agency_id)
    if account and account.encrypted_secret:
        db.delete(account)
        db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# BolnaAgent CRUD
# ---------------------------------------------------------------------------


@router.get("/agents/{agent_id}", response_model=BolnaAgentOut)
def get_bolna_agent_config(
    agent_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_reno_agent(db, user, agent_id)
    return _bolna_agent_out(_get_bolna_agent(db, user, agent_id))


@router.post("/agents/{agent_id}", response_model=BolnaAgentOut)
async def create_bolna_agent(
    agent_id: uuid.UUID,
    payload: BolnaAgentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    reno_agent = _get_reno_agent(db, user, agent_id)
    existing = bolna_calls.get_bolna_agent(db, user.agency_id, agent_id)
    if existing:
        raise HTTPException(status_code=409, detail="A Bolna configuration already exists for this agent. Use PUT to update it.")

    data = payload.model_dump()
    if data.get("bolna_agent_id") is not None:
        data["bolna_agent_id"] = data["bolna_agent_id"].strip() or None

    ba = BolnaAgent(
        agency_id=user.agency_id,
        agent_id=agent_id,
        **data,
        created_at=now_utc(),
        updated_at=now_utc(),
    )
    db.add(ba)
    db.flush()

    try:
        await bolna_calls.sync_to_bolna(db, ba, reno_agent)
    except (bolna_calls.BolnaSetupError, BolnaError) as exc:
        # Store with error — user can fix credentials and re-sync.
        log.warning("Bolna sync failed for new agent %s: %s", agent_id, exc)

    # Mark the Reno AI agent as using Bolna as its voice provider.
    reno_agent.voice_provider = "bolna"
    db.commit()
    return _bolna_agent_out(ba)


@router.put("/agents/{agent_id}", response_model=BolnaAgentOut)
async def update_bolna_agent(
    agent_id: uuid.UUID,
    payload: BolnaAgentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    reno_agent = _get_reno_agent(db, user, agent_id)
    ba = _get_bolna_agent(db, user, agent_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key == "bolna_agent_id" and value is not None:
            value = value.strip() or None
        setattr(ba, key, value)
    ba.updated_at = now_utc()
    db.flush()

    try:
        await bolna_calls.sync_to_bolna(db, ba, reno_agent)
    except (bolna_calls.BolnaSetupError, BolnaError) as exc:
        log.warning("Bolna sync failed on update for agent %s: %s", agent_id, exc)

    db.commit()
    return _bolna_agent_out(ba)


@router.post("/agents/{agent_id}/sync", response_model=BolnaAgentOut)
async def sync_bolna_agent(
    agent_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Explicitly sync this agent to Bolna cloud and surface any error."""
    reno_agent = _get_reno_agent(db, user, agent_id)
    ba = _get_bolna_agent(db, user, agent_id)
    try:
        await bolna_calls.sync_to_bolna(db, ba, reno_agent)
    except (bolna_calls.BolnaSetupError, BolnaError) as exc:
        db.commit()
        raise _setup_error(exc) from exc
    db.commit()
    return _bolna_agent_out(ba)


@router.delete("/agents/{agent_id}", status_code=204)
async def delete_bolna_agent(
    agent_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    reno_agent = _get_reno_agent(db, user, agent_id)
    ba = _get_bolna_agent(db, user, agent_id)
    await bolna_calls.delete_from_bolna(db, ba)
    db.delete(ba)
    reno_agent.voice_provider = "elevenlabs"  # revert to default
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# Outbound calls
# ---------------------------------------------------------------------------


@router.post("/agents/{agent_id}/call", response_model=BolnaCallOut)
async def make_outbound_call(
    agent_id: uuid.UUID,
    payload: BolnaCallRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_reno_agent(db, user, agent_id)
    ba = _get_bolna_agent(db, user, agent_id)
    try:
        call = await bolna_calls.initiate_outbound_call(
            db,
            ba,
            customer_number=payload.customer_number,
            from_number=payload.from_number,
            customer_name=payload.customer_name,
            call_reason=payload.call_reason,
        )
    except (bolna_calls.BolnaSetupError, BolnaError) as exc:
        raise _setup_error(exc) from exc
    db.commit()
    return BolnaCallOut(
        id=call.id,
        bolna_call_id=call.bolna_call_id,
        direction=call.direction,
        caller_number=call.caller_number,
        customer_name=call.customer_name,
        call_reason=call.call_reason,
        duration_seconds=call.duration_seconds,
        status=call.status,
        transfer_occurred=call.transfer_occurred,
        campaign_id=call.campaign_id,
        started_at=call.started_at,
        ended_at=call.ended_at,
    )


# ---------------------------------------------------------------------------
# Call history
# ---------------------------------------------------------------------------


@router.get("/calls", response_model=list[BolnaCallOut])
def list_calls(
    agent_id: uuid.UUID | None = None,
    direction: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    bolna_agent_db_id = None
    if agent_id:
        ba = bolna_calls.get_bolna_agent(db, user.agency_id, agent_id)
        bolna_agent_db_id = ba.id if ba else None

    calls = bolna_calls.list_calls(
        db,
        user.agency_id,
        bolna_agent_db_id=bolna_agent_db_id,
        direction=direction,
        limit=min(limit, 200),
        offset=offset,
    )
    return [
        BolnaCallOut(
            id=c.id,
            bolna_call_id=c.bolna_call_id,
            direction=c.direction,
            caller_number=c.caller_number,
            customer_name=c.customer_name,
            call_reason=c.call_reason,
            duration_seconds=c.duration_seconds,
            status=c.status,
            transfer_occurred=c.transfer_occurred,
            campaign_id=c.campaign_id,
            started_at=c.started_at,
            ended_at=c.ended_at,
        )
        for c in calls
    ]


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------


@router.post("/agents/{agent_id}/campaigns", response_model=BolnaCampaignOut)
async def create_campaign(
    agent_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    name: str = Form(...),
    from_phone_number: str | None = Form(default=None),
    calling_hours_start: str | None = Form(default=None),
    calling_hours_end: str | None = Form(default=None),
    csv_file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_reno_agent(db, user, agent_id)
    ba = _get_bolna_agent(db, user, agent_id)

    content = await csv_file.read()
    try:
        csv_text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        csv_text = content.decode("latin-1")

    try:
        campaign = bolna_calls.create_campaign_from_csv(
            db,
            ba,
            name=name,
            csv_content=csv_text,
            from_phone_number=from_phone_number,
            calling_hours_start=calling_hours_start,
            calling_hours_end=calling_hours_end,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.commit()
    db.refresh(campaign)
    # Run in the background immediately (no schedule).
    background_tasks.add_task(bolna_calls.run_campaign_bg, campaign.id)
    return _campaign_out(campaign)


@router.get("/campaigns", response_model=list[BolnaCampaignOut])
def list_campaigns(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [_campaign_out(c) for c in bolna_calls.list_campaigns(db, user.agency_id)]


@router.get("/campaigns/{campaign_id}", response_model=BolnaCampaignOut)
def get_campaign(campaign_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _campaign_out(_get_campaign(db, user, campaign_id))


@router.put("/campaigns/{campaign_id}/pause", response_model=BolnaCampaignOut)
def pause_campaign(campaign_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    campaign = _get_campaign(db, user, campaign_id)
    if campaign.status not in ("pending", "running"):
        raise HTTPException(status_code=400, detail="Only pending or running campaigns can be paused.")
    campaign.status = "paused"
    db.commit()
    return _campaign_out(campaign)


@router.put("/campaigns/{campaign_id}/resume", response_model=BolnaCampaignOut)
async def resume_campaign(
    campaign_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    campaign = _get_campaign(db, user, campaign_id)
    if campaign.status != "paused":
        raise HTTPException(status_code=400, detail="Only paused campaigns can be resumed.")
    campaign.status = "pending"
    db.commit()
    background_tasks.add_task(bolna_calls.run_campaign_bg, campaign.id)
    return _campaign_out(campaign)


# ---------------------------------------------------------------------------
# Webhook & Knowledge tool (public, unauthenticated)
# ---------------------------------------------------------------------------


@public_router.post("/agents/{agent_id}/knowledge", dependencies=[Depends(phone_call_rate_limit)])
async def bolna_knowledge_tool(agent_id: uuid.UUID, request: Request, db: Session = Depends(get_db)):
    """Tool endpoint Bolna can call during a live call to search Reno AI's knowledge base."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    query = str((body or {}).get("query") or "").strip()
    if not query:
        return {"result": ""}
    text = bolna_calls.query_knowledge_for_bolna(db, agent_id, query)
    return {"result": text}


@public_router.post("/webhook", dependencies=[Depends(phone_call_rate_limit)])
async def bolna_webhook(request: Request, db: Session = Depends(get_db)):
    """Receive Bolna call status updates.

    Bolna sends a POST with JSON payload. We update the BolnaCall record.
    If VOICE_WEBHOOK_SECRET is configured, require it in X-Webhook-Secret.
    """
    import os
    expected_secret = os.environ.get("VOICE_WEBHOOK_SECRET", "").strip()
    if expected_secret:
        provided = (request.headers.get("x-webhook-secret") or "").strip()
        if provided != expected_secret:
            raise HTTPException(status_code=401, detail="Invalid webhook secret")

    try:
        payload = await request.json()
    except Exception:
        log.warning("Bolna webhook: invalid JSON body")
        return {"ok": False, "detail": "Invalid JSON"}

    try:
        bolna_calls.handle_webhook(db, payload if isinstance(payload, dict) else {})
        db.commit()
    except Exception:
        log.exception("Bolna webhook processing failed")
        db.rollback()
    return {"ok": True}
