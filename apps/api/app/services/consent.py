"""Contact consent registry and multilingual STOP-keyword detection."""

import uuid

from sqlalchemy.orm import Session

from ..models import ConsentEvent, Contact, now_utc


STOP_KEYWORDS = frozenset({
    "stop", "stopall", "unsubscribe", "cancel", "end", "quit", "optout", "opt out", "opt-out",
    "baja", "parar", "detener", "salir", "cancelar", "no mas", "no más",
    "रोको", "बंद करो", "स्टॉप",
})


def is_opt_out_message(text: str) -> bool:
    """True when the visitor message is an explicit opt-out / STOP request."""
    cleaned = " ".join(text.strip().lower().split())
    return cleaned in STOP_KEYWORDS


def record_consent(
    db: Session,
    agency_id: uuid.UUID,
    contact: Contact,
    status: str,
    source: str = "",
) -> ConsentEvent:
    """Update the contact's consent state and append an immutable ConsentEvent."""
    now = now_utc()
    contact.consent_status = status
    contact.consent_source = source[:80]
    contact.consent_at = now
    event = ConsentEvent(
        agency_id=agency_id,
        client_id=contact.client_id,
        contact_id=contact.id,
        status=status,
        source=source[:80],
        created_at=now,
    )
    db.add(event)
    return event


def can_send_to_contact(contact: Contact | None) -> tuple[bool, str]:
    """Check whether outbound messaging is permitted for this contact."""
    if contact is None:
        return True, ""
    if contact.blocked_at is not None:
        return False, "Contact is blocked"
    if contact.consent_status == "opted_out":
        return False, "Contact has opted out"
    return True, ""
