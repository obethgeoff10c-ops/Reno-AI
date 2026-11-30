"""Security & Compliance Center + Multi-Workspace Management Router."""

import uuid
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import (
    Agency,
    LoginAttempt,
    User,
    UserSession,
    Workspace,
    now_utc,
)
from ..security import decode_access_claims, decrypt_secret, encrypt_secret
from ..services.audit import record_activity, require_rbac_role
from ..services.security_center import (
    build_agency_data_export,
    generate_totp_secret,
    totp_uri,
    verify_totp_code,
)
from ..slugs import unique_slug

router = APIRouter(tags=["Security & Workspaces"])


# ---------------------------------------------------------------------------
# Security & Compliance Center
# ---------------------------------------------------------------------------


@router.get("/security/overview")
def security_overview(
    access_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    agency = db.get(Agency, user.agency_id)
    claims = decode_access_claims(access_token) if access_token else None
    current_jti = claims.get("jti") if claims else None

    sessions = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.last_active_at.desc())
    ).all()

    recent_attempts = db.scalars(
        select(LoginAttempt)
        .where(LoginAttempt.agency_id == user.agency_id)
        .order_by(LoginAttempt.created_at.desc())
        .limit(30)
    ).all()

    since_24h = now_utc() - timedelta(hours=24)
    failed_24h = db.scalar(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.agency_id == user.agency_id,
            LoginAttempt.success.is_(False),
            LoginAttempt.created_at >= since_24h,
        )
    ) or 0

    return {
        "mfa_enabled": user.mfa_enabled,
        "email_verified": user.email_verified,
        "data_retention_days": agency.data_retention_days if agency else 365,
        "suspicious_activity_alert": failed_24h >= 5,
        "failed_logins_24h": int(failed_24h),
        "sessions": [
            {
                "id": str(s.id),
                "device_label": s.device_label,
                "ip_address": s.ip_address,
                "is_current": bool(current_jti and s.token_jti == current_jti),
                "last_active_at": s.last_active_at,
                "created_at": s.created_at,
            }
            for s in sessions
        ],
        "login_history": [
            {
                "id": str(a.id),
                "email": a.email,
                "ip_address": a.ip_address,
                "success": a.success,
                "failure_reason": a.failure_reason,
                "created_at": a.created_at,
            }
            for a in recent_attempts
        ],
    }


@router.post("/security/mfa/setup")
def setup_mfa(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    secret = generate_totp_secret()
    user.mfa_secret_encrypted = encrypt_secret(secret)
    db.commit()
    return {"secret": secret, "otpauth_uri": totp_uri(secret, user.email)}


class MfaVerifyPayload(BaseModel):
    code: str = Field(min_length=6, max_length=12)


@router.post("/security/mfa/enable")
def enable_mfa(payload: MfaVerifyPayload, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not user.mfa_secret_encrypted:
        raise HTTPException(status_code=400, detail="Run MFA setup first")
    secret = decrypt_secret(user.mfa_secret_encrypted)
    if not verify_totp_code(secret, payload.code):
        raise HTTPException(status_code=400, detail="Invalid 6-digit authentication code")
    user.mfa_enabled = True
    record_activity(db, user.agency_id, user.id, "security.mfa_enabled", "user", str(user.id), "")
    db.commit()
    return {"mfa_enabled": True}


@router.post("/security/mfa/disable")
def disable_mfa(payload: MfaVerifyPayload, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.mfa_enabled and user.mfa_secret_encrypted:
        secret = decrypt_secret(user.mfa_secret_encrypted)
        if not verify_totp_code(secret, payload.code):
            raise HTTPException(status_code=400, detail="Invalid 6-digit authentication code")
    user.mfa_enabled = False
    user.mfa_secret_encrypted = None
    record_activity(db, user.agency_id, user.id, "security.mfa_disabled", "user", str(user.id), "")
    db.commit()
    return {"mfa_enabled": False}


@router.post("/security/sessions/{session_id}/revoke")
def revoke_session(session_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sess = db.scalar(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user.id))
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    sess.revoked_at = now_utc()
    record_activity(db, user.agency_id, user.id, "security.session_revoked", "session", str(sess.id), "")
    db.commit()
    return {"revoked": True}


@router.post("/security/sessions/revoke-all")
def revoke_all_other_sessions(
    access_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    claims = decode_access_claims(access_token) if access_token else None
    current_jti = claims.get("jti") if claims else None
    sessions = db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ).all()
    count = 0
    for s in sessions:
        if current_jti and s.token_jti == current_jti:
            continue
        s.revoked_at = now_utc()
        count += 1
    db.commit()
    return {"revoked_count": count}


class RetentionUpdate(BaseModel):
    data_retention_days: int = Field(ge=30, le=3650)


@router.patch("/security/retention")
def update_retention(payload: RetentionUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_rbac_role(user, "admin")
    agency = db.get(Agency, user.agency_id)
    if not agency:
        raise HTTPException(status_code=404, detail="Organization not found")
    agency.data_retention_days = payload.data_retention_days
    record_activity(db, user.agency_id, user.id, "security.retention_updated", "agency", str(agency.id), f"{payload.data_retention_days}d")
    db.commit()
    return {"data_retention_days": agency.data_retention_days}


@router.get("/security/export")
def export_organization_data(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_rbac_role(user, "admin")
    data = build_agency_data_export(db, user.agency_id)
    record_activity(db, user.agency_id, user.id, "security.data_exported", "agency", str(user.agency_id), "")
    db.commit()
    return JSONResponse(
        content=data,
        headers={"Content-Disposition": "attachment; filename=renoai-organization-export.json"},
    )


# ---------------------------------------------------------------------------
# Multi-Workspace Management
# ---------------------------------------------------------------------------


@router.get("/workspaces")
def list_workspaces(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(Workspace).where(Workspace.agency_id == user.agency_id).order_by(Workspace.is_default.desc(), Workspace.created_at)
    ).all()
    if not rows:
        ws = Workspace(agency_id=user.agency_id, name="Default Workspace", slug="default", is_default=True)
        db.add(ws)
        db.commit()
        db.refresh(ws)
        rows = [ws]
    return [
        {
            "id": str(w.id),
            "name": w.name,
            "slug": w.slug,
            "description": w.description,
            "is_default": w.is_default,
            "created_at": w.created_at,
        }
        for w in rows
    ]


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=500)


@router.post("/workspaces", status_code=status.HTTP_201_CREATED)
def create_workspace(payload: WorkspaceCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_rbac_role(user, "admin")
    ws = Workspace(
        agency_id=user.agency_id,
        name=payload.name.strip(),
        slug=unique_slug(db, Workspace, "slug", payload.name.strip()),
        description=payload.description.strip(),
        is_default=False,
    )
    db.add(ws)
    record_activity(db, user.agency_id, user.id, "workspace.created", "workspace", ws.slug, ws.name)
    db.commit()
    db.refresh(ws)
    return {"id": str(ws.id), "name": ws.name, "slug": ws.slug, "description": ws.description, "is_default": ws.is_default}
