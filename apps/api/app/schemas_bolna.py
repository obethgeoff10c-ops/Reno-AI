"""Pydantic schemas for the Bolna voice agent API."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Bolna account (API key stored in call_accounts provider="bolna")
# ---------------------------------------------------------------------------

class BolnaAccountIn(BaseModel):
    api_key: str = Field(min_length=1, max_length=400)


class BolnaAccountOut(BaseModel):
    provider: str = "bolna"
    configured: bool
    stored: bool
    source: str = "agency"
    secret_hint: str = ""
    last_error: str | None = None


class BolnaAccountTest(BaseModel):
    ok: bool
    message: str


# ---------------------------------------------------------------------------
# BolnaAgent create/update/out
# ---------------------------------------------------------------------------

class BolnaAgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    bolna_agent_id: str | None = Field(default=None, max_length=80)
    language: str = Field(default="tanglish", pattern="^(tanglish|ta|en)$")
    telephony_provider: str = Field(default="vobiz", pattern="^(vobiz|plivo|twilio)$")
    stt_provider: str = Field(default="sarvam", max_length=80)
    stt_model: str = Field(default="saaras:v4", max_length=80)
    tts_provider: str = Field(default="sarvam", max_length=80)
    tts_model: str = Field(default="bulbul:v3", max_length=80)
    tts_voice: str = Field(default="", max_length=80)
    llm_provider: str = Field(default="openai", max_length=80)
    llm_model: str = Field(default="gpt-4.1-mini", max_length=180)
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int = Field(default=400, ge=50, le=4096)
    welcome_message: str = Field(default="", max_length=1000)
    inbound_enabled: bool = False
    inbound_phone_number: str | None = Field(default=None, max_length=32)
    call_timeout_seconds: int = Field(default=300, ge=30, le=3600)
    transfer_number: str | None = Field(default=None, max_length=32)
    transfer_message: str = Field(
        default="Oru nimisham, ungala namma team kitta connect panren.",
        max_length=500,
    )


class BolnaAgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    bolna_agent_id: str | None = Field(default=None, max_length=80)
    language: str | None = Field(default=None, pattern="^(tanglish|ta|en)$")
    telephony_provider: str | None = Field(default=None, pattern="^(vobiz|plivo|twilio)$")
    stt_provider: str | None = Field(default=None, max_length=80)
    stt_model: str | None = Field(default=None, max_length=80)
    tts_provider: str | None = Field(default=None, max_length=80)
    tts_model: str | None = Field(default=None, max_length=80)
    tts_voice: str | None = Field(default=None, max_length=80)
    llm_provider: str | None = Field(default=None, max_length=80)
    llm_model: str | None = Field(default=None, max_length=180)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=50, le=4096)
    welcome_message: str | None = Field(default=None, max_length=1000)
    inbound_enabled: bool | None = None
    inbound_phone_number: str | None = Field(default=None, max_length=32)
    call_timeout_seconds: int | None = Field(default=None, ge=30, le=3600)
    transfer_number: str | None = Field(default=None, max_length=32)
    transfer_message: str | None = Field(default=None, max_length=500)


class BolnaAgentOut(BaseModel):
    id: uuid.UUID
    agent_id: uuid.UUID
    bolna_agent_id: str | None
    name: str
    language: str
    telephony_provider: str
    stt_provider: str
    stt_model: str
    tts_provider: str
    tts_model: str
    tts_voice: str
    llm_provider: str
    llm_model: str
    temperature: float
    max_tokens: int
    welcome_message: str
    inbound_enabled: bool
    inbound_phone_number: str | None
    call_timeout_seconds: int
    transfer_number: str | None
    transfer_message: str
    last_error: str | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Outbound call
# ---------------------------------------------------------------------------

class BolnaCallRequest(BaseModel):
    customer_number: str = Field(min_length=4, max_length=32)
    from_number: str = Field(min_length=4, max_length=32)
    customer_name: str | None = Field(default=None, max_length=180)
    call_reason: str | None = Field(default=None, max_length=300)


class BolnaCallOut(BaseModel):
    id: uuid.UUID
    bolna_call_id: str | None
    direction: str
    caller_number: str | None
    customer_name: str | None
    call_reason: str | None
    duration_seconds: int | None
    status: str
    transfer_occurred: bool
    campaign_id: uuid.UUID | None
    started_at: datetime
    ended_at: datetime | None


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------

class BolnaCampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    from_phone_number: str | None = Field(default=None, max_length=32)
    calling_hours_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    calling_hours_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    scheduled_at: datetime | None = None


class BolnaCampaignOut(BaseModel):
    id: uuid.UUID
    bolna_agent_db_id: uuid.UUID
    name: str
    status: str
    total_calls: int
    success_count: int
    fail_count: int
    calling_hours_start: str | None
    calling_hours_end: str | None
    from_phone_number: str | None
    scheduled_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Webhook
# ---------------------------------------------------------------------------

class BolnaWebhookIn(BaseModel):
    """Bolna sends call status updates to our webhook URL."""
    call_id: str | None = None
    conversation_id: str | None = None
    status: str | None = None
    duration: int | None = None
    transfer_occurred: bool | None = None
