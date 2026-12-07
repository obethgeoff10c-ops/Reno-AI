"""Reliable outbound messaging pipeline with idempotency, window/consent enforcement, and dead-letter replay."""

from datetime import datetime, timedelta
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Contact, OutboundQueueItem, now_utc
from .consent import can_send_to_contact
from .whatsapp_templates import window_is_open


def enqueue_outbound(
    db: Session,
    agency_id: uuid.UUID,
    client_id: uuid.UUID,
    channel_type: str,
    channel_id: uuid.UUID,
    contact: Contact | None,
    idempotency_key: str,
    payload: dict,
    *,
    last_inbound_at: datetime | None = None,
    is_template: bool = False,
    enforce_window: bool = False,
) -> OutboundQueueItem:
    """Enqueue an outbound message after verifying consent, optional 24h window, and idempotency."""
    existing = db.scalar(
        select(OutboundQueueItem).where(OutboundQueueItem.idempotency_key == idempotency_key)
    )
    if existing:
        return existing

    allowed, reason = can_send_to_contact(contact)
    if not allowed:
        raise ValueError(reason)

    if enforce_window and not is_template and not window_is_open(last_inbound_at):
        raise ValueError("24-hour customer service window is closed; an approved template is required")

    item = OutboundQueueItem(
        agency_id=agency_id,
        client_id=client_id,
        channel_type=channel_type,
        channel_id=channel_id,
        contact_id=contact.id if contact else None,
        idempotency_key=idempotency_key[:120],
        payload=payload,
        status="pending",
        attempts=0,
        next_attempt_at=now_utc(),
    )
    db.add(item)
    return item


def mark_failed_or_dead_letter(db: Session, item: OutboundQueueItem, error: str) -> OutboundQueueItem:
    item.attempts += 1
    item.last_error = error[:2000]
    if item.attempts >= item.max_attempts:
        item.status = "dead_letter"
    else:
        delay_s = (2 ** item.attempts) * 30
        item.next_attempt_at = now_utc() + timedelta(seconds=delay_s)
    return item


def replay_dead_letter(item: OutboundQueueItem) -> OutboundQueueItem:
    item.status = "pending"
    item.attempts = 0
    item.last_error = None
    item.next_attempt_at = now_utc()
    return item
