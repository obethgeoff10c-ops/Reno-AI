"""Team Collaboration (RBAC, Invites, Activity Logs) & Notification Center router."""

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import ActivityLog, Notification, TeamInvite, User
from ..services.audit import record_activity, require_rbac_role

router = APIRouter(tags=["Team & Notifications"])


# ---------------------------------------------------------------------------
# Team & RBAC
# ---------------------------------------------------------------------------

@router.get("/team/members")
def list_team_members(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(User).where(User.agency_id == user.agency_id).order_by(User.created_at)).all()
    return [
        {"id": str(u.id), "name": u.name, "email": u.email, "rbac_role": u.rbac_role, "created_at": u.created_at}
        for u in rows
    ]


class RoleUpdate(BaseModel):
    rbac_role: str = Field(pattern=r"^(owner|admin|manager|agent|viewer)$")


@router.patch("/team/members/{member_id}")
def update_member_role(
    member_id: uuid.UUID, payload: RoleUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    require_rbac_role(user, "admin")
    target = db.scalar(select(User).where(User.id == member_id, User.agency_id == user.agency_id))
    if not target:
        raise HTTPException(status_code=404, detail="Team member not found")
    target.rbac_role = payload.rbac_role
    record_activity(db, user.agency_id, user.id, "team.role_updated", "user", str(target.id), payload.rbac_role)
    db.commit()
    return {"id": str(target.id), "rbac_role": target.rbac_role}


class InviteCreate(BaseModel):
    email: EmailStr
    rbac_role: str = Field(default="agent", pattern=r"^(admin|manager|agent|viewer)$")
    department: str = Field(default="", max_length=120)


@router.get("/team/invites")
def list_invites(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(TeamInvite).where(TeamInvite.agency_id == user.agency_id).order_by(TeamInvite.created_at.desc())
    ).all()
    return [
        {
            "id": str(i.id),
            "email": i.email,
            "rbac_role": i.rbac_role,
            "department": i.department,
            "status": i.status,
            "created_at": i.created_at,
        }
        for i in rows
    ]


@router.post("/team/invites", status_code=status.HTTP_201_CREATED)
def create_invite(payload: InviteCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_rbac_role(user, "admin")
    inv = TeamInvite(
        agency_id=user.agency_id,
        email=str(payload.email).lower(),
        rbac_role=payload.rbac_role,
        department=payload.department.strip(),
        token=secrets.token_urlsafe(24),
        invited_by=user.id,
    )
    db.add(inv)
    record_activity(db, user.agency_id, user.id, "team.invited", "invite", inv.email, inv.rbac_role)
    db.commit()
    db.refresh(inv)
    return {"id": str(inv.id), "email": inv.email, "rbac_role": inv.rbac_role, "status": inv.status}


@router.delete("/team/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invite(invite_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_rbac_role(user, "admin")
    inv = db.scalar(select(TeamInvite).where(TeamInvite.id == invite_id, TeamInvite.agency_id == user.agency_id))
    if not inv:
        raise HTTPException(status_code=404, detail="Invite not found")
    db.delete(inv)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/team/activity")
def list_activity_logs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(ActivityLog).where(ActivityLog.agency_id == user.agency_id).order_by(ActivityLog.created_at.desc()).limit(100)
    ).all()
    return [
        {
            "id": str(a.id),
            "action": a.action,
            "target_type": a.target_type,
            "target_id": a.target_id,
            "detail": a.detail,
            "created_at": a.created_at,
        }
        for a in rows
    ]


# ---------------------------------------------------------------------------
# Notification Center
# ---------------------------------------------------------------------------

@router.get("/notifications")
def list_notifications(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(Notification)
        .where(Notification.agency_id == user.agency_id)
        .order_by(Notification.created_at.desc())
        .limit(100)
    ).all()
    unread = db.scalar(
        select(func.count(Notification.id)).where(
            Notification.agency_id == user.agency_id, Notification.is_read.is_(False)
        )
    ) or 0
    return {
        "unread_count": int(unread),
        "items": [
            {
                "id": str(n.id),
                "category": n.category,
                "title": n.title,
                "body": n.body,
                "is_read": n.is_read,
                "link": n.link,
                "created_at": n.created_at,
            }
            for n in rows
        ],
    }


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    row = db.scalar(
        select(Notification).where(Notification.id == notification_id, Notification.agency_id == user.agency_id)
    )
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found")
    row.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all_read(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(Notification).where(Notification.agency_id == user.agency_id, Notification.is_read.is_(False))
    ).all()
    for r in rows:
        r.is_read = True
    db.commit()
    return {"ok": True, "marked": len(rows)}
