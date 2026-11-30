"""Business CRM & AI Sales/Marketing Automation router."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, Contact, CrmCompany, CrmDeal, CrmNote, CrmTask, MarketingCampaign, User
from ..services.ai import chat_completion
from ..services.audit import push_notification, record_activity
from ..services.providers import resolve_agent_credentials

router = APIRouter(tags=["CRM & Campaigns"])


# ---------------------------------------------------------------------------
# CRM Contacts, Companies, Deals, Notes, Tasks
# ---------------------------------------------------------------------------

class ContactUpdateCrm(BaseModel):
    lead_score: int | None = Field(default=None, ge=0, le=100)
    lifecycle_stage: str | None = Field(default=None, max_length=40)
    segment: str | None = Field(default=None, max_length=80)
    company_id: uuid.UUID | None = None


@router.get("/crm/contacts")
def list_crm_contacts(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(Contact).where(Contact.agency_id == user.agency_id).order_by(Contact.updated_at.desc()).limit(200)
    ).all()
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "phone": c.phone,
            "email": c.email,
            "lead_score": c.lead_score,
            "lifecycle_stage": c.lifecycle_stage,
            "segment": c.segment,
            "company_id": str(c.company_id) if c.company_id else None,
            "created_at": c.created_at,
        }
        for c in rows
    ]


@router.patch("/crm/contacts/{contact_id}")
def update_crm_contact(
    contact_id: uuid.UUID, payload: ContactUpdateCrm, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    c = db.scalar(select(Contact).where(Contact.id == contact_id, Contact.agency_id == user.agency_id))
    if not c:
        raise HTTPException(status_code=404, detail="Contact not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    return {"id": str(c.id), "lead_score": c.lead_score, "lifecycle_stage": c.lifecycle_stage, "segment": c.segment}


@router.post("/crm/contacts/{contact_id}/notes", status_code=status.HTTP_201_CREATED)
def add_contact_note(
    contact_id: uuid.UUID, payload: dict, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    c = db.scalar(select(Contact).where(Contact.id == contact_id, Contact.agency_id == user.agency_id))
    if not c:
        raise HTTPException(status_code=404, detail="Contact not found")
    body = str(payload.get("body") or "").strip()
    if not body:
        raise HTTPException(status_code=422, detail="Note body is required")
    note = CrmNote(agency_id=user.agency_id, contact_id=c.id, author_id=user.id, body=body)
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"id": str(note.id), "body": note.body, "created_at": note.created_at}


@router.get("/crm/contacts/{contact_id}/notes")
def list_contact_notes(contact_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(CrmNote)
        .where(CrmNote.contact_id == contact_id, CrmNote.agency_id == user.agency_id)
        .order_by(CrmNote.created_at.desc())
    ).all()
    return [{"id": str(n.id), "body": n.body, "created_at": n.created_at} for n in rows]


class CompanyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    domain: str = ""
    industry: str = ""
    size: str = ""


@router.get("/crm/companies")
def list_companies(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(CrmCompany).where(CrmCompany.agency_id == user.agency_id)).all()
    return [{"id": str(r.id), "name": r.name, "domain": r.domain, "industry": r.industry, "size": r.size} for r in rows]


@router.post("/crm/companies", status_code=status.HTTP_201_CREATED)
def create_company(payload: CompanyCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = CrmCompany(agency_id=user.agency_id, **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": str(row.id), "name": row.name, "domain": row.domain, "industry": row.industry, "size": row.size}


class DealCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    stage: str = Field(default="qualified", pattern=r"^(lead|qualified|proposal|negotiation|won|lost)$")
    value_usd: float = Field(default=0, ge=0)
    contact_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None


class DealUpdate(BaseModel):
    stage: str | None = Field(default=None, pattern=r"^(lead|qualified|proposal|negotiation|won|lost)$")
    value_usd: float | None = Field(default=None, ge=0)


@router.get("/crm/deals")
def list_deals(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(CrmDeal).where(CrmDeal.agency_id == user.agency_id).order_by(CrmDeal.updated_at.desc())
    ).all()
    return [
        {
            "id": str(d.id),
            "title": d.title,
            "stage": d.stage,
            "value_usd": float(d.value_usd),
            "contact_id": str(d.contact_id) if d.contact_id else None,
            "company_id": str(d.company_id) if d.company_id else None,
            "created_at": d.created_at,
        }
        for d in rows
    ]


@router.post("/crm/deals", status_code=status.HTTP_201_CREATED)
def create_deal(payload: DealCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = CrmDeal(agency_id=user.agency_id, owner_id=user.id, **payload.model_dump())
    db.add(row)
    push_notification(db, user.agency_id, "new_lead", f"New deal: {row.title}", f"Stage: {row.stage} · ${row.value_usd:,.2f}", link="/crm")
    db.commit()
    db.refresh(row)
    return {"id": str(row.id), "title": row.title, "stage": row.stage, "value_usd": float(row.value_usd)}


@router.patch("/crm/deals/{deal_id}")
def update_deal(deal_id: uuid.UUID, payload: DealUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.scalar(select(CrmDeal).where(CrmDeal.id == deal_id, CrmDeal.agency_id == user.agency_id))
    if not row:
        raise HTTPException(status_code=404, detail="Deal not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    db.commit()
    return {"id": str(row.id), "stage": row.stage, "value_usd": float(row.value_usd)}


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    contact_id: uuid.UUID | None = None


@router.get("/crm/tasks")
def list_crm_tasks(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(CrmTask).where(CrmTask.agency_id == user.agency_id).order_by(CrmTask.created_at.desc())).all()
    return [{"id": str(t.id), "title": t.title, "status": t.status, "created_at": t.created_at} for t in rows]


@router.post("/crm/tasks", status_code=status.HTTP_201_CREATED)
def create_crm_task(payload: TaskCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = CrmTask(agency_id=user.agency_id, assignee_id=user.id, **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": str(row.id), "title": row.title, "status": row.status}


@router.patch("/crm/tasks/{task_id}")
def toggle_crm_task(task_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.scalar(select(CrmTask).where(CrmTask.id == task_id, CrmTask.agency_id == user.agency_id))
    if not row:
        raise HTTPException(status_code=404, detail="Task not found")
    row.status = "done" if row.status == "open" else "open"
    db.commit()
    return {"id": str(row.id), "status": row.status}


# ---------------------------------------------------------------------------
# AI Sales & Marketing Campaigns (Consent & Approval Gated)
# ---------------------------------------------------------------------------

class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    campaign_type: str = Field(default="outreach", pattern=r"^(outreach|follow_up|appointment|abandoned_cart)$")
    channel: str = Field(default="email", pattern=r"^(email|whatsapp|sms)$")
    segment: str = ""
    agent_id: uuid.UUID | None = None
    subject: str = ""
    body_template: str = ""


@router.get("/campaigns")
def list_campaigns(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(MarketingCampaign).where(MarketingCampaign.agency_id == user.agency_id).order_by(MarketingCampaign.created_at.desc())
    ).all()
    return [
        {
            "id": str(c.id),
            "name": c.name,
            "campaign_type": c.campaign_type,
            "channel": c.channel,
            "segment": c.segment,
            "subject": c.subject,
            "body_template": c.body_template,
            "status": c.status,
            "consent_confirmed": c.consent_confirmed,
            "sent_count": c.sent_count,
            "reply_count": c.reply_count,
            "created_at": c.created_at,
        }
        for c in rows
    ]


@router.post("/campaigns", status_code=status.HTTP_201_CREATED)
def create_campaign(payload: CampaignCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = MarketingCampaign(agency_id=user.agency_id, **payload.model_dump())
    db.add(row)
    record_activity(db, user.agency_id, user.id, "campaign.created", "campaign", str(row.id), row.name)
    db.commit()
    db.refresh(row)
    return {"id": str(row.id), "name": row.name, "status": row.status, "consent_confirmed": row.consent_confirmed}


@router.post("/campaigns/{campaign_id}/generate-copy")
async def generate_campaign_copy(
    campaign_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    c = db.scalar(
        select(MarketingCampaign).where(MarketingCampaign.id == campaign_id, MarketingCampaign.agency_id == user.agency_id)
    )
    if not c or not c.agent_id:
        raise HTTPException(status_code=400, detail="Campaign must be linked to an AI agent to generate copy")
    agent = db.scalar(select(Agent).where(Agent.id == c.agent_id, Agent.agency_id == user.agency_id))
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    creds = resolve_agent_credentials(db, agent)
    if not creds:
        raise HTTPException(status_code=400, detail="Agent has no configured AI provider credentials")
    comp = await chat_completion(
        agent.provider,
        creds[0],
        creds[1],
        agent.model,
        [
            {"role": "system", "content": "Write concise, personalized B2B outreach copy with a clear call to action."},
            {"role": "user", "content": f"Campaign: {c.name}\nType: {c.campaign_type}\nChannel: {c.channel}\nSegment: {c.segment or 'All'}"},
        ],
    )
    c.body_template = comp.text
    db.commit()
    return {"body_template": c.body_template}


@router.post("/campaigns/{campaign_id}/approve")
def approve_and_launch_campaign(
    campaign_id: uuid.UUID, payload: dict, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    if not payload.get("consent_confirmed"):
        raise HTTPException(status_code=422, detail="Explicit recipient consent confirmation is required before launching.")
    c = db.scalar(
        select(MarketingCampaign).where(MarketingCampaign.id == campaign_id, MarketingCampaign.agency_id == user.agency_id)
    )
    if not c:
        raise HTTPException(status_code=404, detail="Campaign not found")
    c.consent_confirmed = True
    c.approved_by = user.id
    c.status = "approved"
    record_activity(db, user.agency_id, user.id, "campaign.approved", "campaign", str(c.id), c.name)
    db.commit()
    return {"id": str(c.id), "status": c.status, "consent_confirmed": c.consent_confirmed}
