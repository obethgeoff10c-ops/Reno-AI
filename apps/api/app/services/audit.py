<<<<<<< HEAD
"""RBAC, activity audit logging, and notification center helpers."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import ActivityLog, Notification, User

RBAC_HIERARCHY = {"viewer": 1, "agent": 2, "manager": 3, "admin": 4, "owner": 5}


def require_rbac_role(user: User, min_role: str) -> None:
    current = RBAC_HIERARCHY.get(getattr(user, "rbac_role", "owner") or "owner", 5)
    needed = RBAC_HIERARCHY.get(min_role, 1)
    if current < needed:
        raise HTTPException(status_code=403, detail=f"Requires '{min_role}' role or higher.")


def record_activity(
    db: Session,
    agency_id,
    actor_id,
    action: str,
    target_type: str = "",
    target_id: str = "",
    detail: str = "",
) -> None:
    db.add(
        ActivityLog(
            agency_id=agency_id,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            detail=detail[:1000],
        )
    )


def push_notification(
    db: Session,
    agency_id,
    category: str,
    title: str,
    body: str = "",
    *,
    user_id=None,
    link: str = "",
) -> Notification:
    row = Notification(
        agency_id=agency_id,
        user_id=user_id,
        category=category,
        title=title[:200],
        body=body[:2000],
        link=link[:255],
    )
    db.add(row)
    db.flush()
    return row
=======
"""Agency-scoped audit log helper."""

from sqlalchemy.orm import Session

from ..models import AuditLog, User


def record_audit(
    db: Session,
    user: User,
    action: str,
    resource_type: str,
    resource_id: str = "",
    details: dict | None = None,
) -> AuditLog:
    """Append an audit log entry inside the caller's session."""
    entry = AuditLog(
        agency_id=user.agency_id,
        user_id=user.id,
        user_email=user.email,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        details=details or {},
    )
    db.add(entry)
    return entry
>>>>>>> baf0d9b (feat(reno-ai): expand autonomous AI platform, voice integrations, intelligence and governance)
