"""Phase 6 endpoints: Mini-CRM pipeline, Bookings engine, and Skill Packs."""

from datetime import date, datetime, timedelta
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Agent, AgentEvalCase, AgentQA, Booking, Client, Contact, User
from ..schemas import AgentOut
from ..services.audit import record_audit
from ..services.booking import available_slots, create_booking
from .agents import _agent, _validate_client
from .phase5 import _contact_for_user


router = APIRouter(tags=["Phase 6"])


_SKILL_PACKS = [
    {
        "id": "clinic-booking",
        "name": "Clinic Booking Assistant",
        "vertical": "Healthcare",
        "description": "Qualifies patient visit type, checks open slots, books appointments, and sends prep instructions.",
        "instructions": "Collect patient name, preferred service, date, and time. Only confirm appointments after verifying availability. Never provide medical diagnoses.",
        "personality": "Warm, reassuring, and clear.",
        "qa_pairs": [
            {"question": "What should I bring to my first visit?", "answer": "Please bring a valid photo ID and any relevant prior medical records."},
        ],
        "eval_cases": [
            {"question": "Can I book a dental cleaning tomorrow morning?", "expected_answer": "I can help schedule your dental cleaning. May I have your name and preferred time?"},
        ],
    },
    {
        "id": "real-estate-qualifier",
        "name": "Real-Estate Lead Qualifier",
        "vertical": "Real Estate",
        "description": "Captures budget, preferred neighborhood, timeline, and scores buyer/renter leads.",
        "instructions": "Ask one discovery question at a time: buy vs. rent, budget range, preferred area, and move-in timeline. Hand off hot leads to the sales team.",
        "personality": "Consultative, sharp, and responsive.",
        "qa_pairs": [],
        "eval_cases": [
            {"question": "I'm looking for a 3BHK apartment under 80L.", "expected_answer": "Great! Which neighborhood are you considering, and what is your target move-in timeline?"},
        ],
    },
    {
        "id": "restaurant-ordering",
        "name": "Restaurant Ordering & Reservations",
        "vertical": "Hospitality",
        "description": "Takes table reservations and delivery orders with dietary notes and order confirmation.",
        "instructions": "Confirm party size, date, and time for reservations, or items, delivery address, and phone for orders. Repeat the full summary before confirming.",
        "personality": "Friendly, fast, and hospitable.",
        "qa_pairs": [],
        "eval_cases": [],
    },
    {
        "id": "logistics-tracking",
        "name": "Logistics & Shipment Tracker",
        "vertical": "Logistics",
        "description": "Handles tracking lookups, delivery ETAs, address changes, and damaged-parcel escalations.",
        "instructions": "Ask for the tracking or order ID first. Escalate damaged or lost shipment claims to a human agent with full context.",
        "personality": "Efficient, transparent, and calm.",
        "qa_pairs": [],
        "eval_cases": [],
    },
]


class PipelineUpdateIn(BaseModel):
    pipeline_stage: Literal["new", "qualified", "proposal", "won", "lost"] | None = None
    lead_score: int | None = Field(default=None, ge=0, le=100)
    notes: str | None = Field(default=None, max_length=4000)


class BookingIn(BaseModel):
    client_id: uuid.UUID
    agent_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    service_name: str = Field(min_length=1, max_length=180)
    customer_name: str = Field(default="", max_length=180)
    starts_at: datetime
    duration_minutes: int = Field(default=30, ge=5, le=480)
    timezone: str = Field(default="UTC", max_length=80)
    notes: str = Field(default="", max_length=2000)


class BookingUpdateIn(BaseModel):
    status: Literal["confirmed", "rescheduled", "cancelled"] | None = None
    starts_at: datetime | None = None
    duration_minutes: int = Field(default=30, ge=5, le=480)
    notes: str | None = Field(default=None, max_length=2000)


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    client_id: uuid.UUID
    agent_id: uuid.UUID | None
    contact_id: uuid.UUID | None
    service_name: str
    customer_name: str
    starts_at: datetime
    ends_at: datetime
    timezone: str
    status: str
    notes: str
    created_at: datetime


class PackInstallIn(BaseModel):
    client_id: uuid.UUID
    name: str | None = Field(default=None, min_length=1, max_length=180)


# --- Mini-CRM Pipeline -------------------------------------------------------


@router.get("/clients/{client_id}/pipeline")
def get_client_pipeline(client_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _validate_client(db, user, client_id)
    contacts = list(
        db.scalars(select(Contact).where(Contact.client_id == client_id).order_by(Contact.lead_score.desc(), Contact.updated_at.desc()).limit(200)).all()
    )
    counts: dict[str, int] = {"new": 0, "qualified": 0, "proposal": 0, "won": 0, "lost": 0}
    for c in contacts:
        counts[c.pipeline_stage] = counts.get(c.pipeline_stage, 0) + 1
    return {
        "counts": counts,
        "contacts": [
            {
                "id": str(c.id),
                "name": c.name,
                "phone": c.phone,
                "email": c.email,
                "pipeline_stage": c.pipeline_stage,
                "lead_score": c.lead_score,
                "consent_status": c.consent_status,
            }
            for c in contacts
        ],
    }


@router.patch("/contacts/{contact_id}/pipeline")
def update_contact_pipeline(
    contact_id: uuid.UUID, payload: PipelineUpdateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    contact = _contact_for_user(db, user, contact_id)
    if payload.pipeline_stage is not None:
        contact.pipeline_stage = payload.pipeline_stage
    if payload.lead_score is not None:
        contact.lead_score = payload.lead_score
    if payload.notes is not None:
        contact.notes = payload.notes
    db.commit()
    return {
        "id": str(contact.id),
        "pipeline_stage": contact.pipeline_stage,
        "lead_score": contact.lead_score,
        "notes": contact.notes,
    }


# --- Bookings Engine ---------------------------------------------------------


@router.get("/bookings", response_model=list[BookingOut])
def list_bookings(
    client_id: uuid.UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Booking).where(Booking.agency_id == user.agency_id)
    if client_id:
        stmt = stmt.where(Booking.client_id == client_id)
    if status_filter:
        stmt = stmt.where(Booking.status == status_filter)
    return list(db.scalars(stmt.order_by(Booking.starts_at.asc()).limit(100)).all())


@router.get("/bookings/slots")
def get_booking_slots(
    client_id: uuid.UUID,
    day: date,
    tz_name: str = "UTC",
    duration_minutes: int = Query(default=30, ge=10, le=240),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _validate_client(db, user, client_id)
    return available_slots(db, client_id, day, tz_name=tz_name, duration_minutes=duration_minutes)


@router.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_new_booking(payload: BookingIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _validate_client(db, user, payload.client_id)
    if payload.agent_id:
        _agent(db, user, payload.agent_id)
    try:
        booking = create_booking(
            db,
            user.agency_id,
            payload.client_id,
            payload.service_name,
            payload.starts_at,
            duration_minutes=payload.duration_minutes,
            tz_name=payload.timezone,
            agent_id=payload.agent_id,
            contact_id=payload.contact_id,
            customer_name=payload.customer_name,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    record_audit(db, user, "booking.create", "booking", str(booking.id), {"service": booking.service_name})
    db.commit()
    db.refresh(booking)
    return booking


@router.patch("/bookings/{booking_id}", response_model=BookingOut)
def update_booking(
    booking_id: uuid.UUID, payload: BookingUpdateIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    booking = db.scalar(select(Booking).where(Booking.id == booking_id, Booking.agency_id == user.agency_id))
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    if payload.starts_at is not None:
        booking.starts_at = payload.starts_at
        booking.ends_at = payload.starts_at + timedelta(minutes=payload.duration_minutes)
        if payload.status is None:
            booking.status = "rescheduled"
    if payload.status is not None:
        booking.status = payload.status
    if payload.notes is not None:
        booking.notes = payload.notes
    db.commit()
    db.refresh(booking)
    return booking


# --- Skill Packs -------------------------------------------------------------


@router.get("/skill-packs")
def list_skill_packs(user: User = Depends(get_current_user)):
    return _SKILL_PACKS


@router.post("/skill-packs/{pack_id}/install", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
def install_skill_pack(
    pack_id: str, payload: PackInstallIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    _validate_client(db, user, payload.client_id)
    pack = next((p for p in _SKILL_PACKS if p["id"] == pack_id), None)
    if not pack:
        raise HTTPException(status_code=404, detail="Skill pack not found")
    agent = Agent(
        agency_id=user.agency_id,
        client_id=payload.client_id,
        name=(payload.name or pack["name"]).strip(),
        instructions=pack["instructions"],
        personality=pack["personality"],
        prompt_language="en",
        guardrails_config={"prompt_injection_defense": True, "pii_redaction": False, "blocked_topics": [], "refusal_message": "", "max_output_chars": 0},
        is_active=False,
    )
    db.add(agent)
    db.flush()
    for idx, qa in enumerate(pack.get("qa_pairs") or []):
        db.add(AgentQA(agent_id=agent.id, position=idx, question=qa["question"], answer=qa["answer"]))
    for case in pack.get("eval_cases") or []:
        db.add(AgentEvalCase(agent_id=agent.id, question=case["question"], expected_answer=case["expected_answer"], tags=[pack_id]))
    record_audit(db, user, "skill_pack.install", "agent", str(agent.id), {"pack_id": pack_id})
    db.commit()
    return _agent(db, user, agent.id)
