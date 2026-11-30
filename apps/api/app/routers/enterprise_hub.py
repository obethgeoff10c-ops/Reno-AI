"""Business Integrations Hub & Omnichannel Connectors router."""

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import BusinessIntegration, IntegrationSyncLog, OmnichannelConnector, User
from ..security import encrypt_secret
from ..services.audit import push_notification, record_activity
from ..services.enterprise_integrations import (
    INTEGRATION_CATALOG,
    verify_integration_credentials,
    verify_omnichannel_connector,
)

router = APIRouter(tags=["Enterprise Hub"])


# ---------------------------------------------------------------------------
# Business Integrations Hub
# ---------------------------------------------------------------------------

class ConnectIntegrationRequest(BaseModel):
    credentials: dict = {}
    scopes: list[str] = []


@router.get("/integrations-hub")
def list_business_integrations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stored = {
        row.provider: row
        for row in db.scalars(
            select(BusinessIntegration).where(BusinessIntegration.agency_id == user.agency_id)
        ).all()
    }
    items = []
    for entry in INTEGRATION_CATALOG:
        row = stored.get(entry["provider"])
        items.append(
            {
                **entry,
                "id": str(row.id) if row else None,
                "status": row.status if row else "disconnected",
                "account_label": row.account_label if row else "",
                "scopes": row.scopes if row else [],
                "last_error": row.last_error if row else None,
                "last_synced_at": row.last_synced_at if row else None,
            }
        )
    return items


@router.post("/integrations-hub/{provider}/connect")
async def connect_business_integration(
    provider: str,
    payload: ConnectIntegrationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    entry = next((x for x in INTEGRATION_CATALOG if x["provider"] == provider), None)
    if not entry:
        raise HTTPException(status_code=404, detail="Unknown integration provider")

    ok, account_label, err = await verify_integration_credentials(provider, payload.credentials)
    row = db.scalar(
        select(BusinessIntegration).where(
            BusinessIntegration.agency_id == user.agency_id,
            BusinessIntegration.provider == provider,
        )
    )
    if row is None:
        row = BusinessIntegration(
            agency_id=user.agency_id,
            provider=provider,
            auth_type=entry["auth_type"],
        )
        db.add(row)

    if ok:
        row.encrypted_credentials = encrypt_secret(json.dumps(payload.credentials))
        row.scopes = payload.scopes
        row.status = "connected"
        row.account_label = account_label
        row.last_error = None
        row.last_synced_at = datetime.now(timezone.utc)
        db.flush()
        db.add(
            IntegrationSyncLog(
                integration_id=row.id,
                agency_id=user.agency_id,
                action="connect",
                status="ok",
                detail=f"Verified as {account_label}",
            )
        )
        record_activity(db, user.agency_id, user.id, "integration.connected", "integration", provider, account_label)
    else:
        row.status = "error"
        row.last_error = err
        db.flush()
        db.add(
            IntegrationSyncLog(
                integration_id=row.id,
                agency_id=user.agency_id,
                action="connect",
                status="error",
                detail=err,
            )
        )
        push_notification(
            db,
            user.agency_id,
            "integration_alert",
            f"{entry['label']} connection failed",
            err,
            link="/integrations",
        )
    db.commit()
    if not ok:
        raise HTTPException(status_code=422, detail=err)
    return {"provider": provider, "status": row.status, "account_label": row.account_label}


@router.delete("/integrations-hub/{provider}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_business_integration(provider: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.scalar(
        select(BusinessIntegration).where(
            BusinessIntegration.agency_id == user.agency_id,
            BusinessIntegration.provider == provider,
        )
    )
    if row:
        row.status = "disconnected"
        row.encrypted_credentials = ""
        row.account_label = ""
        row.last_error = None
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/integrations-hub/{provider}/logs")
def integration_logs(provider: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.scalar(
        select(BusinessIntegration).where(
            BusinessIntegration.agency_id == user.agency_id,
            BusinessIntegration.provider == provider,
        )
    )
    if not row:
        return []
    logs = db.scalars(
        select(IntegrationSyncLog)
        .where(IntegrationSyncLog.integration_id == row.id)
        .order_by(IntegrationSyncLog.created_at.desc())
        .limit(30)
    ).all()
    return [{"id": str(l.id), "action": l.action, "status": l.status, "detail": l.detail, "created_at": l.created_at} for l in logs]


# ---------------------------------------------------------------------------
# Omnichannel Connectors (Email, Slack, MS Teams, SMS)
# ---------------------------------------------------------------------------

class ConnectorCreate(BaseModel):
    channel_type: str = Field(pattern=r"^(email|slack|teams|sms)$")
    name: str = Field(min_length=1, max_length=180)
    agent_id: uuid.UUID | None = None
    config: dict


@router.get("/omnichannel/connectors")
def list_omnichannel_connectors(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(OmnichannelConnector)
        .where(OmnichannelConnector.agency_id == user.agency_id)
        .order_by(OmnichannelConnector.created_at.desc())
    ).all()
    return [
        {
            "id": str(r.id),
            "channel_type": r.channel_type,
            "name": r.name,
            "agent_id": str(r.agent_id) if r.agent_id else None,
            "status": r.status,
            "last_error": r.last_error,
            "verified_at": r.verified_at,
        }
        for r in rows
    ]


@router.post("/omnichannel/connectors", status_code=status.HTTP_201_CREATED)
async def create_omnichannel_connector(
    payload: ConnectorCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    ok, err = await verify_omnichannel_connector(payload.channel_type, payload.config)
    if not ok:
        raise HTTPException(status_code=422, detail=err)
    row = OmnichannelConnector(
        agency_id=user.agency_id,
        agent_id=payload.agent_id,
        channel_type=payload.channel_type,
        name=payload.name.strip(),
        encrypted_config=encrypt_secret(json.dumps(payload.config)),
        status="connected",
        verified_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": str(row.id),
        "channel_type": row.channel_type,
        "name": row.name,
        "status": row.status,
        "verified_at": row.verified_at,
    }


@router.delete("/omnichannel/connectors/{connector_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_omnichannel_connector(
    connector_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    row = db.scalar(
        select(OmnichannelConnector).where(
            OmnichannelConnector.id == connector_id,
            OmnichannelConnector.agency_id == user.agency_id,
        )
    )
    if not row:
        raise HTTPException(status_code=404, detail="Connector not found")
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
