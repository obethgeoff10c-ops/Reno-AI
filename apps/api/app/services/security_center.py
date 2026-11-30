"""Security & Compliance Center helpers: RFC 6238 TOTP MFA, session parsing, GDPR/DPDP export."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    ActivityLog,
    Agency,
    Agent,
    Client,
    Contact,
    Conversation,
    LoginAttempt,
    Message,
    User,
    UserSession,
)


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_uri(secret: str, email: str, issuer: str = "RENO AI") -> str:
    label = urllib.parse.quote(f"{issuer}:{email}")
    params = urllib.parse.urlencode({"secret": secret, "issuer": issuer, "algorithm": "SHA1", "digits": "6", "period": "30"})
    return f"otpauth://totp/{label}?{params}"


def _totp_at(secret: str, counter: int) -> str:
    padded = secret.upper() + "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def verify_totp_code(secret: str, code: str, window: int = 1) -> bool:
    clean = code.strip().replace(" ", "")
    if len(clean) != 6 or not clean.isdigit():
        return False
    now_step = int(time.time()) // 30
    for delta in range(-window, window + 1):
        if hmac.compare_digest(_totp_at(secret, now_step + delta), clean):
            return True
    return False


def parse_device_label(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    os_name = "Unknown OS"
    if "mac" in ua:
        os_name = "macOS"
    elif "windows" in ua:
        os_name = "Windows"
    elif "iphone" in ua or "ipad" in ua:
        os_name = "iOS"
    elif "android" in ua:
        os_name = "Android"
    elif "linux" in ua:
        os_name = "Linux"

    browser = "Browser"
    if "edg/" in ua:
        browser = "Edge"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua and "chrome" not in ua:
        browser = "Safari"
    return f"{browser} on {os_name}"


def build_agency_data_export(db: Session, agency_id: uuid.UUID) -> dict:
    """Build a structured JSON export of the organization's data (GDPR / DPDP portability)."""
    agency = db.get(Agency, agency_id)
    users = db.scalars(select(User).where(User.agency_id == agency_id)).all()
    clients = db.scalars(select(Client).where(Client.agency_id == agency_id)).all()
    agents = db.scalars(select(Agent).where(Agent.agency_id == agency_id)).all()
    contacts = db.scalars(select(Contact).where(Contact.agency_id == agency_id)).all()
    conversations = db.scalars(select(Conversation).where(Conversation.agency_id == agency_id).limit(500)).all()
    audit_logs = db.scalars(select(ActivityLog).where(ActivityLog.agency_id == agency_id).order_by(ActivityLog.created_at.desc()).limit(500)).all()

    return {
        "export_format": "renoai-gdpr-dpdp-v1",
        "organization": {
            "id": str(agency.id),
            "name": agency.name,
            "slug": agency.slug,
            "data_retention_days": agency.data_retention_days,
            "created_at": agency.created_at.isoformat() if agency.created_at else None,
        } if agency else None,
        "users": [
            {"id": str(u.id), "name": u.name, "email": u.email, "rbac_role": u.rbac_role, "created_at": u.created_at.isoformat()}
            for u in users
        ],
        "clients": [
            {"id": str(c.id), "name": c.name, "industry": c.industry, "timezone": c.timezone, "created_at": c.created_at.isoformat()}
            for c in clients
        ],
        "agents": [
            {"id": str(a.id), "name": a.name, "role": a.role, "is_active": a.is_active, "created_at": a.created_at.isoformat()}
            for a in agents
        ],
        "contacts": [
            {"id": str(ct.id), "name": ct.name, "email": ct.email, "phone": ct.phone, "created_at": ct.created_at.isoformat()}
            for ct in contacts
        ],
        "conversations_sample": [
            {"id": str(cv.id), "channel": cv.channel, "status": cv.status, "mode": cv.mode, "created_at": cv.created_at.isoformat()}
            for cv in conversations
        ],
        "activity_logs": [
            {"action": al.action, "target_type": al.target_type, "target_id": al.target_id, "created_at": al.created_at.isoformat()}
            for al in audit_logs
        ],
    }
