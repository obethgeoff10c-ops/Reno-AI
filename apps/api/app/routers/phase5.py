"""Phase 5 endpoints: consent registry, reliable outbound queue/DLQ, WhatsApp health, and interactive messages."""

from datetime import datetime
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Client, ConsentEvent, Contact, OutboundQueueItem, User, WhatsAppChannel, WhatsAppCloudChannel
from ..services.audit import record_audit
from ..services.consent import record_consent
from ..services.outbound_pipeline import enqueue_outbound, replay_dead_letter
from ..services.whatsapp_interactive import build_list_menu, build_reply_buttons


router = APIRouter(tags=["Phase 5"])


class ConsentUpdateIn(BaseModel):
    status: Literal["opted_in", "opted_out"]
    source: str = Field(default="manual", max_length=80)


class ConsentEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    client_id: uuid.UUID
    contact_id: uuid.UUID
    status: str
    source: str
    created_at: datetime


class OutboundEnqueueIn(BaseModel):
    client_id: uuid.UUID
    channel_type: Literal["whatsapp", "whatsapp_cloud"] = "whatsapp_cloud"
    channel_id: uuid.UUID
    contact_id: uuid.UUID | None = None
    idempotency_key: str = Field(min_length=1, max_length=120)
    payload: dict
    is_template: bool = False
    enforce_window: bool = True
    last_inbound_at: datetime | None = None


class OutboundQueueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    channel_type: str
    channel_id: uuid.UUID
    contact_id: uuid.UUID | None
    idempotency_key: str
    status: str
    attempts: int
    max_attempts: int
    last_error: str | None
    next_attempt_at: datetime
    created_at: datetime
    sent_at: datetime | None


class InteractivePreviewIn(BaseModel):
    mode: Literal["buttons", "list"] = "buttons"
    body_text: str = Field(min_length=1, max_length=1024)
    footer: str = Field(default="", max_length=60)
    buttons: list[dict[str, str]] = Field(default_factory=list)
    button_label: str = Field(default="Options", max_length=20)
    sections: list[dict] = Field(default_factory=list)


def _contact_for_user(db: Session, user: User, contact_id: uuid.UUID) -> Contact:
    contact = db.scalar(
        select(Contact)
        .join(Client, Contact.client_id == Client.id)
        .where(Contact.id == contact_id, Client.agency_id == user.agency_id)
    )
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    return contact


# --- Consent Registry --------------------------------------------------------


@router.get("/contacts/{contact_id}/consent")
def get_contact_consent(contact_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    contact = _contact_for_user(db, user, contact_id)
    return {
        "contact_id": str(contact.id),
        "consent_status": contact.consent_status,
        "consent_source": contact.consent_source,
        "consent_at": contact.consent_at,
    }


@router.put("/contacts/{contact_id}/consent")
def update_contact_consent(
    contact_id: uuid.UUID, payload: ConsentUpdateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    contact = _contact_for_user(db, user, contact_id)
    record_consent(db, user.agency_id, contact, payload.status, payload.source)
    record_audit(db, user, "consent.update", "contact", str(contact.id), {"status": payload.status, "source": payload.source})
    db.commit()
    return {
        "contact_id": str(contact.id),
        "consent_status": contact.consent_status,
        "consent_source": contact.consent_source,
        "consent_at": contact.consent_at,
    }


@router.get("/consent/events", response_model=list[ConsentEventOut])
def list_consent_events(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return list(
        db.scalars(
            select(ConsentEvent)
            .where(ConsentEvent.agency_id == user.agency_id)
            .order_by(ConsentEvent.created_at.desc())
            .limit(limit)
        ).all()
    )


# --- Reliable Outbound Queue & Dead-Letter Replay ----------------------------


@router.get("/outbound/queue", response_model=list[OutboundQueueOut])
def list_outbound_queue(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(OutboundQueueItem).where(OutboundQueueItem.agency_id == user.agency_id)
    if status_filter:
        stmt = stmt.where(OutboundQueueItem.status == status_filter)
    return list(db.scalars(stmt.order_by(OutboundQueueItem.created_at.desc()).limit(limit)).all())


@router.post("/outbound/queue", response_model=OutboundQueueOut, status_code=status.HTTP_201_CREATED)
def enqueue_outbound_message(
    payload: OutboundEnqueueIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    client = db.scalar(select(Client).where(Client.id == payload.client_id, Client.agency_id == user.agency_id))
    if not client:
        raise HTTPException(status_code=400, detail="Selected client does not exist")
    contact = _contact_for_user(db, user, payload.contact_id) if payload.contact_id else None
    try:
        item = enqueue_outbound(
            db,
            user.agency_id,
            payload.client_id,
            payload.channel_type,
            payload.channel_id,
            contact,
            payload.idempotency_key,
            payload.payload,
            last_inbound_at=payload.last_inbound_at,
            is_template=payload.is_template,
            enforce_window=payload.enforce_window,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    db.commit()
    db.refresh(item)
    return item


@router.post("/outbound/queue/{item_id}/replay", response_model=OutboundQueueOut)
def replay_outbound_item(item_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = db.scalar(
        select(OutboundQueueItem).where(OutboundQueueItem.id == item_id, OutboundQueueItem.agency_id == user.agency_id)
    )
    if not item:
        raise HTTPException(status_code=404, detail="Outbound queue item not found")
    replay_dead_letter(item)
    record_audit(db, user, "outbound.replay", "outbound_queue", str(item.id))
    db.commit()
    db.refresh(item)
    return item


# --- Number Health & Quality Monitor -----------------------------------------


@router.get("/whatsapp/health")
def whatsapp_health_monitor(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    qr_channels = list(db.scalars(select(WhatsAppChannel).where(WhatsAppChannel.agency_id == user.agency_id)).all())
    cloud_channels = list(db.scalars(select(WhatsAppCloudChannel).where(WhatsAppCloudChannel.agency_id == user.agency_id)).all())
    dead_letters = db.scalar(
        select(func.count(OutboundQueueItem.id)).where(
            OutboundQueueItem.agency_id == user.agency_id, OutboundQueueItem.status == "dead_letter"
        )
    ) or 0
    opted_out = db.scalar(
        select(func.count(Contact.id))
        .join(Client, Contact.client_id == Client.id)
        .where(Client.agency_id == user.agency_id, Contact.consent_status == "opted_out")
    ) or 0

    lines = [
        *[
            {
                "id": str(ch.id),
                "type": "whatsapp_qr",
                "label": ch.phone_number or ch.label or "WhatsApp QR",
                "status": ch.status,
                "healthy": ch.status == "connected",
            }
            for ch in qr_channels
        ],
        *[
            {
                "id": str(ch.id),
                "type": "whatsapp_cloud",
                "label": ch.display_phone_number or ch.label or "WhatsApp Cloud",
                "status": ch.status,
                "healthy": ch.status in ("connected", "active"),
            }
            for ch in cloud_channels
        ],
    ]
    return {
        "lines": lines,
        "total_lines": len(lines),
        "healthy_lines": sum(1 for line in lines if line["healthy"]),
        "dead_letter_count": int(dead_letters),
        "opted_out_contacts": int(opted_out),
    }


# --- Interactive Message Builder Preview -------------------------------------


@router.post("/whatsapp/interactive/preview")
def preview_interactive_message(payload: InteractivePreviewIn, user: User = Depends(get_current_user)):
    try:
        if payload.mode == "list":
            return build_list_menu(payload.body_text, payload.button_label, payload.sections, footer=payload.footer)
        return build_reply_buttons(payload.body_text, payload.buttons, footer=payload.footer)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
