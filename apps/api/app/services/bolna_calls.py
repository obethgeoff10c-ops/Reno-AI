"""Bolna AI voice agent orchestration for Reno AI.

This module mirrors the role that phone_calls.py plays for ElevenLabs — it
owns all the logic for Bolna-powered voice agents: account management, agent
creation/sync, outbound calls, campaign execution, inbound webhook handling,
and call-history queries.

Key design notes
----------------
- The Bolna API key is stored encrypted in call_accounts (provider="bolna"),
  exactly like the ElevenLabs key. It is never returned in API responses.
- Each Reno AI voice agent that uses Bolna has exactly one BolnaAgent row
  that holds its Bolna cloud agent ID and configuration.
- Outbound calls and campaign calls are tracked in bolna_calls /
  bolna_campaign_calls, not in the inbox conversation tables — Bolna call
  transcripts are stored in Bolna's own cloud.
- Knowledge retrieval uses the existing knowledge.py service so the same
  documents uploaded to an agent serve both chat and voice channels.
"""

import csv
import io
import json
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import new_session
from ..models import (
    Agent,
    BolnaAgent,
    BolnaCall,
    BolnaCampaign,
    BolnaCampaignCall,
    CallAccount,
    now_utc,
)
from ..security import decrypt_secret, encrypt_secret
from .knowledge import build_knowledge, build_system_prompt, retrieve_knowledge
from .telephony.bolna import (
    BolnaError,
    create_agent,
    delete_agent,
    get_call_logs,
    make_call,
    update_agent,
    validate_key,
)

log = logging.getLogger(__name__)

PROVIDER = "bolna"

# ---------------------------------------------------------------------------
# Tanglish / language presets
# ---------------------------------------------------------------------------

LANGUAGE_PRESETS = {
    "tanglish": {
        "language": "tanglish",
        "stt_provider": "sarvam",
        "stt_model": "saaras:v4",
        "tts_provider": "sarvam",
        "tts_model": "bulbul:v3",
        "llm_provider": "openai",
        "llm_model": "gpt-4.1-mini",
        "temperature": 0.3,
        "max_tokens": 400,
    },
    "ta": {
        "language": "ta",
        "stt_provider": "sarvam",
        "stt_model": "saaras:v4",
        "tts_provider": "sarvam",
        "tts_model": "bulbul:v3",
        "llm_provider": "openai",
        "llm_model": "gpt-4.1-mini",
        "temperature": 0.3,
        "max_tokens": 400,
    },
    "en": {
        "language": "en",
        "stt_provider": "deepgram",
        "stt_model": "nova-2",
        "tts_provider": "elevenlabs",
        "tts_model": "",
        "llm_provider": "openai",
        "llm_model": "gpt-4.1-mini",
        "temperature": 0.3,
        "max_tokens": 400,
    },
}

TANGLISH_SYSTEM_PROMPT = (
    "Nee oru customer support executive. "
    "Tamil la pesuravanga kitta Tamil la pesuvom, English la pesuravanga kitta English la pesuvom, "
    "mix pannuvanga kitta Tanglish la pesuvom — just like a real Chennai support person. "
    "Replies short ah vachu, conversational ah irukanum. "
    "Knowledge base la irukara info mattum use paNNu — information invent pannidathe. "
    "Customer name, order ID kekkathe unless necessary. "
    "OTP, CVV, password, payment details ethuvum kekkadhe — ethuvum sollathe. "
    "Human transfer request vandha, 'Oru nimisham, ungala namma team kitta connect panren' sollu. "
    "Call timeout la, 'Thanks for calling! Oru nalla naal!' sollu."
)

PHONE_RULES = {
    "tanglish": (
        "PHONE CALL: Nee phone la pesura — text la illai.\n"
        "- Short sentences la pesuvom, one or two per turn. No lists, markdown, emojis or links.\n"
        "- Numbers digit by digit sonnuvom when reciting phone numbers or codes.\n"
        "- One detail at a time kekku; already sonna details repeat kekkadhe.\n"
        "- Customer bye solluvanga or no more help thaevai illai nu sonna, goodbye sollu and end call.\n"
    ),
    "ta": (
        "PHONE CALL: Nee phone la pesura — text la illai.\n"
        "- Kurukkiya vaakkiyangal pesuvom, oru or rendu per turn. Lists, markdown, emojis vendam.\n"
        "- Numbers digit by digit solluvom.\n"
        "- Oru nimisham — customer bye sollivittanga or thevai illai nu sonnanga, goodbye sollu.\n"
    ),
    "en": (
        "PHONE CALL: you are speaking on the phone, not writing.\n"
        "- Answer in short sentences, one or two per turn. No lists, markdown, emojis or links.\n"
        "- Say numbers digit by digit for phone numbers and codes.\n"
        "- Ask for details one at a time; never repeat a question already answered.\n"
        "- When the caller says goodbye, say goodbye in one sentence and end the call.\n"
    ),
}


# ---------------------------------------------------------------------------
# Account helpers (Bolna API key in call_accounts)
# ---------------------------------------------------------------------------


class BolnaSetupError(RuntimeError):
    """The operator needs to fix something before Bolna calls can work."""


def get_account(db: Session, agency_id: uuid.UUID) -> CallAccount | None:
    return db.scalar(
        select(CallAccount).where(CallAccount.agency_id == agency_id, CallAccount.provider == PROVIDER)
    )


def get_api_key(db: Session, agency_id: uuid.UUID) -> str:
    account = get_account(db, agency_id)
    if not account or not account.encrypted_secret:
        raise BolnaSetupError("Bolna API key is not configured. Add it in Settings › Phone calls.")
    raw = decrypt_secret(account.encrypted_secret)
    try:
        secret = json.loads(raw)
    except ValueError:
        secret = {"api_key": raw}
    api_key = secret.get("api_key", "").strip() if isinstance(secret, dict) else ""
    if not api_key:
        raise BolnaSetupError("Bolna API key is empty. Replace it in Settings › Phone calls.")
    return api_key


def clean_secret(payload: dict) -> dict:
    api_key = (payload.get("api_key") or "").strip()
    if not api_key:
        raise BolnaSetupError("Bolna API key is required.")
    return {"api_key": api_key}


def store_account(db: Session, agency_id: uuid.UUID, secret: dict) -> None:
    account = get_account(db, agency_id)
    encrypted = encrypt_secret(json.dumps(secret))
    hint = f"…{secret['api_key'][-4:]}"
    if account:
        account.encrypted_secret = encrypted
        account.secret_hint = hint
        account.last_error = None
    else:
        account = CallAccount(
            agency_id=agency_id,
            provider=PROVIDER,
            encrypted_secret=encrypted,
            secret_hint=hint,
        )
        db.add(account)


def account_out(db: Session, agency_id: uuid.UUID) -> dict:
    account = get_account(db, agency_id)
    configured = bool(account and account.encrypted_secret and account.enabled)
    return {
        "provider": PROVIDER,
        "configured": configured,
        "stored": bool(account and account.encrypted_secret),
        "source": "agency",
        "secret_hint": (account.secret_hint if account else "") or "",
        "last_error": account.last_error if account else None,
    }


# ---------------------------------------------------------------------------
# BolnaAgent CRUD
# ---------------------------------------------------------------------------


def _build_bolna_config(db: Session, db_agent: BolnaAgent, reno_agent: Agent) -> dict:
    """Assemble the config dict for the Bolna v2 API from our DB rows."""
    # Build the system prompt from the Reno AI agent's knowledge base.
    language = db_agent.language or "tanglish"
    knowledge_text = ""
    try:
        knowledge_text = build_knowledge(db=db, agent=reno_agent)
    except Exception:
        log.warning("Could not load knowledge for bolna agent %s", db_agent.id)

    base_prompt = reno_agent.instructions or TANGLISH_SYSTEM_PROMPT
    phone_rules = PHONE_RULES.get(language, PHONE_RULES["tanglish"])
    system_prompt = f"{base_prompt}\n\n{phone_rules}"
    if knowledge_text:
        system_prompt += f"\n\n## Knowledge Base\n{knowledge_text}"

    return {
        "name": db_agent.name,
        "language": language,
        "telephony_provider": db_agent.telephony_provider or "vobiz",
        "system_prompt": system_prompt,
        "welcome_message": db_agent.welcome_message or "",
        "stt_provider": db_agent.stt_provider,
        "stt_model": db_agent.stt_model,
        "tts_provider": db_agent.tts_provider,
        "tts_model": db_agent.tts_model,
        "tts_voice": db_agent.tts_voice or "",
        "llm_provider": db_agent.llm_provider,
        "llm_model": db_agent.llm_model,
        "temperature": db_agent.temperature,
        "max_tokens": db_agent.max_tokens,
        "call_timeout_seconds": db_agent.call_timeout_seconds or 300,
        "transfer_number": db_agent.transfer_number,
        "transfer_message": db_agent.transfer_message,
    }


async def sync_to_bolna(db: Session, db_agent: BolnaAgent, reno_agent: Agent) -> None:
    """Create or update this agent in the Bolna cloud (v2 API)."""
    try:
        api_key = get_api_key(db, db_agent.agency_id)
        config = _build_bolna_config(db, db_agent, reno_agent)
        if db_agent.bolna_agent_id and db_agent.bolna_agent_id.strip():
            try:
                result = await update_agent(api_key, db_agent.bolna_agent_id.strip(), config)
                bolna_id = result.get("agent_id") or db_agent.bolna_agent_id.strip()
            except BolnaError as exc:
                # If the stored ID no longer exists in Bolna, create a fresh agent.
                if "not found" in str(exc).lower():
                    result = await create_agent(api_key, config)
                    bolna_id = result.get("agent_id") or result.get("id")
                else:
                    raise
        else:
            result = await create_agent(api_key, config)
            bolna_id = result.get("agent_id") or result.get("id")

        if not bolna_id or not str(bolna_id).strip():
            raise BolnaError("Bolna did not return an agent_id when saving the agent.")

        db_agent.bolna_agent_id = str(bolna_id).strip()
        db_agent.last_error = None
    except (BolnaError, BolnaSetupError) as exc:
        db_agent.last_error = str(exc)
        raise


async def delete_from_bolna(db: Session, db_agent: BolnaAgent) -> None:
    """Remove the agent from Bolna cloud if it was ever synced."""
    if not db_agent.bolna_agent_id:
        return
    try:
        api_key = get_api_key(db, db_agent.agency_id)
        await delete_agent(api_key, db_agent.bolna_agent_id)
    except (BolnaSetupError, BolnaError) as exc:
        log.warning("Could not delete Bolna agent %s: %s", db_agent.bolna_agent_id, exc)


def get_bolna_agent(db: Session, agency_id: uuid.UUID, agent_id: uuid.UUID) -> BolnaAgent | None:
    return db.scalar(
        select(BolnaAgent).where(BolnaAgent.agency_id == agency_id, BolnaAgent.agent_id == agent_id)
    )


def get_bolna_agent_by_id(db: Session, agency_id: uuid.UUID, bolna_db_id: uuid.UUID) -> BolnaAgent | None:
    return db.scalar(
        select(BolnaAgent).where(BolnaAgent.agency_id == agency_id, BolnaAgent.id == bolna_db_id)
    )


# ---------------------------------------------------------------------------
# Outbound calls
# ---------------------------------------------------------------------------


_E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")


def _validate_e164(number: str, label: str) -> str:
    cleaned = (number or "").strip().replace(" ", "").replace("-", "")
    if not _E164_RE.match(cleaned):
        raise BolnaSetupError(f"{label} must be in E.164 format with country code (e.g. +919876543210).")
    return cleaned


async def initiate_outbound_call(
    db: Session,
    db_agent: BolnaAgent,
    customer_number: str,
    from_number: str,
    customer_name: str | None = None,
    call_reason: str | None = None,
) -> BolnaCall:
    """Make a single outbound call and record it in bolna_calls.

    Validates phone numbers, ensures the agent is synced in Bolna (auto-syncing
    if not yet synced), and calls POST /call.
    """
    customer_number = _validate_e164(customer_number, "Customer phone number")
    from_number = _validate_e164(from_number, "Caller ID (Vobiz/Bolna number)")

    if not db_agent.bolna_agent_id or not db_agent.bolna_agent_id.strip():
        reno_agent = db.get(Agent, db_agent.agent_id)
        if not reno_agent:
            raise BolnaSetupError("Parent voice agent not found.")
        try:
            await sync_to_bolna(db, db_agent, reno_agent)
            db.flush()
        except (BolnaSetupError, BolnaError) as exc:
            raise BolnaSetupError(f"Agent is not synced with Bolna yet and auto-sync failed: {exc}") from exc

    # Prevent duplicate calls to the same number while one is still active or within 60s.
    cutoff = now_utc() - timedelta(seconds=60)
    recent = db.scalar(
        select(BolnaCall).where(
            BolnaCall.bolna_agent_db_id == db_agent.id,
            BolnaCall.caller_number == customer_number,
            BolnaCall.direction == "outbound",
            BolnaCall.started_at >= cutoff,
            BolnaCall.status.in_(("initiated", "connected")),
        ).limit(1)
    )
    if recent:
        raise BolnaSetupError(f"A call to {customer_number} was already initiated recently.")

    api_key = get_api_key(db, db_agent.agency_id)
    result = await make_call(api_key, db_agent.bolna_agent_id, customer_number, from_number)
    bolna_call_id = result.get("call_id") or result.get("execution_id") or result.get("batch_id") or result.get("id")
    call = BolnaCall(
        agency_id=db_agent.agency_id,
        bolna_agent_db_id=db_agent.id,
        bolna_call_id=str(bolna_call_id) if bolna_call_id else None,
        direction="outbound",
        caller_number=customer_number,
        customer_name=customer_name,
        call_reason=call_reason,
        status="initiated",
        started_at=now_utc(),
    )
    db.add(call)
    return call


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------


def create_campaign_from_csv(
    db: Session,
    db_agent: BolnaAgent,
    name: str,
    csv_content: str,
    from_phone_number: str | None = None,
    calling_hours_start: str | None = None,
    calling_hours_end: str | None = None,
    scheduled_at: datetime | None = None,
) -> BolnaCampaign:
    """Parse a CSV and create a BolnaCampaign with its call rows.

    Expected CSV columns (case-insensitive):
      contact_number / customer_number / phone  — required
      customer_name / name                       — optional
      call_reason / reason                       — optional
    """
    reader = csv.DictReader(io.StringIO(csv_content.strip()))
    rows = list(reader)
    if not rows:
        raise ValueError("The CSV file is empty or has no data rows.")

    # Normalize column headers.
    headers_lower = {h.lower(): h for h in (reader.fieldnames or [])}
    phone_col = next(
        (headers_lower[k] for k in ("contact_number", "customer_number", "phone", "number") if k in headers_lower),
        None,
    )
    if not phone_col:
        raise ValueError("CSV must have a column named contact_number, customer_number, or phone.")
    name_col = next((headers_lower[k] for k in ("customer_name", "name") if k in headers_lower), None)
    reason_col = next((headers_lower[k] for k in ("call_reason", "reason") if k in headers_lower), None)

    campaign = BolnaCampaign(
        agency_id=db_agent.agency_id,
        bolna_agent_db_id=db_agent.id,
        name=name,
        status="pending",
        total_calls=len(rows),
        from_phone_number=from_phone_number,
        calling_hours_start=calling_hours_start,
        calling_hours_end=calling_hours_end,
        scheduled_at=scheduled_at,
    )
    db.add(campaign)
    db.flush()  # get campaign.id

    seen_numbers: set[str] = set()
    kept_rows = 0
    for row in rows:
        phone = (row.get(phone_col) or "").strip()
        if not phone or phone in seen_numbers:
            continue
        seen_numbers.add(phone)
        kept_rows += 1
        db.add(
            BolnaCampaignCall(
                campaign_id=campaign.id,
                customer_number=phone,
                customer_name=row.get(name_col, "").strip() if name_col else None,
                call_reason=row.get(reason_col, "").strip() if reason_col else None,
                status="pending",
            )
        )
    campaign.total_calls = kept_rows

    return campaign


def within_calling_hours(start_hhmm: str | None, end_hhmm: str | None, now: datetime | None = None) -> bool:
    """Return True if now (UTC HH:MM) falls within [start_hhmm, end_hhmm]."""
    if not start_hhmm or not end_hhmm:
        return True
    current = (now or now_utc()).strftime("%H:%M")
    if start_hhmm <= end_hhmm:
        return start_hhmm <= current <= end_hhmm
    # Overnight window e.g. 22:00 - 06:00
    return current >= start_hhmm or current <= end_hhmm


async def run_campaign_bg(campaign_id: uuid.UUID) -> None:
    """Background-safe entry point that opens its own DB session."""
    with new_session() as db:
        campaign = db.get(BolnaCampaign, campaign_id)
        if not campaign or campaign.status == "paused":
            return
        await run_campaign(db, campaign)
        db.commit()


async def run_campaign(db: Session, campaign: BolnaCampaign) -> None:
    """Kick off pending calls in a campaign (call one Bolna API per row).

    In production this would be run as a background task with rate limiting.
    Here we iterate synchronously for simplicity; callers may background this.
    """
    db_agent = db.get(BolnaAgent, campaign.bolna_agent_db_id)
    if not db_agent:
        campaign.status = "failed"
        return

    if not within_calling_hours(campaign.calling_hours_start, campaign.calling_hours_end):
        log.info("Campaign %s paused: outside calling hours (%s-%s)", campaign.id, campaign.calling_hours_start, campaign.calling_hours_end)
        campaign.status = "paused"
        db.flush()
        return

    api_key = get_api_key(db, campaign.agency_id)
    campaign.status = "running"
    db.flush()

    pending = db.scalars(
        select(BolnaCampaignCall).where(
            BolnaCampaignCall.campaign_id == campaign.id,
            BolnaCampaignCall.status == "pending",
        )
    ).all()

    for item in pending:
        db.refresh(campaign)
        if campaign.status == "paused":
            db.flush()
            return
        if not db_agent.bolna_agent_id:
            item.status = "failed"
            campaign.fail_count += 1
            continue
        try:
            result = await make_call(
                api_key,
                db_agent.bolna_agent_id,
                item.customer_number,
                campaign.from_phone_number or "",
            )
            bolna_id = result.get("call_id") or result.get("batch_id")
            item.bolna_call_id = str(bolna_id) if bolna_id else None
            item.status = "initiated"
            item.started_at = now_utc()
            campaign.success_count += 1
            db.add(
                BolnaCall(
                    agency_id=campaign.agency_id,
                    bolna_agent_db_id=db_agent.id,
                    bolna_call_id=item.bolna_call_id,
                    direction="outbound",
                    caller_number=item.customer_number,
                    customer_name=item.customer_name,
                    call_reason=item.call_reason,
                    status="initiated",
                    campaign_id=campaign.id,
                    started_at=now_utc(),
                )
            )
        except (BolnaError, BolnaSetupError) as exc:
            log.warning("Campaign %s: call to %s failed: %s", campaign.id, item.customer_number, exc)
            item.status = "failed"
            campaign.fail_count += 1

    campaign.status = "completed" if campaign.fail_count == 0 else "completed"
    db.flush()


# ---------------------------------------------------------------------------
# Webhook handler
# ---------------------------------------------------------------------------


def handle_webhook(db: Session, payload: dict) -> None:
    """Process a Bolna status/completion webhook.

    Bolna sends call status updates (connected, completed, failed, transferred)
    to the webhook URL we configure per agent. We look up the BolnaCall by
    bolna_call_id and update it.

    Payload fields expected (Bolna v1 format):
      call_id, status, duration, transfer_occurred, timestamp
    """
    bolna_call_id = payload.get("call_id") or payload.get("conversation_id")
    if not bolna_call_id:
        log.debug("Bolna webhook with no call_id: %s", payload)
        return

    call = db.scalar(select(BolnaCall).where(BolnaCall.bolna_call_id == str(bolna_call_id)))
    if not call:
        # Inbound call notification from Bolna: match by Bolna agent_id if present.
        ext_agent_id = payload.get("agent_id")
        if ext_agent_id:
            db_agent = db.scalar(select(BolnaAgent).where(BolnaAgent.bolna_agent_id == str(ext_agent_id)))
            if db_agent:
                call = BolnaCall(
                    agency_id=db_agent.agency_id,
                    bolna_agent_db_id=db_agent.id,
                    bolna_call_id=str(bolna_call_id),
                    direction=payload.get("direction") or "inbound",
                    caller_number=payload.get("caller_number") or payload.get("from_number"),
                    customer_name=payload.get("customer_name"),
                    status="connected",
                    started_at=now_utc(),
                )
                db.add(call)
        if not call:
            log.debug("Bolna webhook for unknown call %s", bolna_call_id)
            return

    new_status = (payload.get("status") or "").lower()
    if new_status in ("completed", "failed", "connected", "transferred"):
        call.status = new_status
    if payload.get("duration"):
        try:
            call.duration_seconds = int(payload["duration"])
        except (TypeError, ValueError):
            pass
    if payload.get("transfer_occurred"):
        call.transfer_occurred = True
    if new_status in ("completed", "failed", "transferred"):
        call.ended_at = now_utc()


# ---------------------------------------------------------------------------
# Call history
# ---------------------------------------------------------------------------


def list_calls(
    db: Session,
    agency_id: uuid.UUID,
    bolna_agent_db_id: uuid.UUID | None = None,
    direction: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[BolnaCall]:
    q = select(BolnaCall).where(BolnaCall.agency_id == agency_id)
    if bolna_agent_db_id:
        q = q.where(BolnaCall.bolna_agent_db_id == bolna_agent_db_id)
    if direction:
        q = q.where(BolnaCall.direction == direction)
    q = q.order_by(BolnaCall.started_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(q).all())


def list_campaigns(db: Session, agency_id: uuid.UUID) -> list[BolnaCampaign]:
    return list(
        db.scalars(
            select(BolnaCampaign)
            .where(BolnaCampaign.agency_id == agency_id)
            .order_by(BolnaCampaign.created_at.desc())
        ).all()
    )


def query_knowledge_for_bolna(db: Session, agent_id: uuid.UUID, query: str) -> str:
    """Retrieve relevant knowledge base snippets for a Bolna voice agent."""
    reno_agent = db.get(Agent, agent_id)
    if not reno_agent:
        return ""
    ba = db.scalar(select(BolnaAgent).where(BolnaAgent.agent_id == agent_id))
    if not ba:
        return ""
    try:
        chunks = retrieve_knowledge(db, reno_agent, query)
        return "\n\n".join(chunks) if chunks else build_knowledge(db=db, agent=reno_agent)
    except Exception:
        log.warning("Knowledge retrieval failed for bolna agent %s", agent_id)
        return ""
