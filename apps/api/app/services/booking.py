"""Timezone-safe appointment & booking engine with double-booking prevention."""

from datetime import date, datetime, time, timedelta, timezone as dt_timezone
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Booking


def _zone(tz_name: str) -> ZoneInfo | dt_timezone:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return dt_timezone.utc


def _overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def available_slots(
    db: Session,
    client_id: uuid.UUID,
    day: date,
    *,
    tz_name: str = "UTC",
    start_hour: int = 9,
    end_hour: int = 17,
    duration_minutes: int = 30,
) -> list[dict]:
    """Return open time slots for ``day`` in ``tz_name`` avoiding existing bookings."""
    tz = _zone(tz_name)
    day_start = datetime.combine(day, time(start_hour, 0), tzinfo=tz)
    day_end = datetime.combine(day, time(end_hour, 0), tzinfo=tz)
    existing = list(
        db.scalars(
            select(Booking).where(
                Booking.client_id == client_id,
                Booking.status.in_(("confirmed", "rescheduled")),
                Booking.ends_at > day_start,
                Booking.starts_at < day_end,
            )
        ).all()
    )
    slots: list[dict] = []
    cursor = day_start
    step = timedelta(minutes=duration_minutes)
    while cursor + step <= day_end:
        slot_end = cursor + step
        if not any(_overlaps(cursor, slot_end, b.starts_at, b.ends_at) for b in existing):
            slots.append({"starts_at": cursor.isoformat(), "ends_at": slot_end.isoformat()})
        cursor = slot_end
    return slots


def create_booking(
    db: Session,
    agency_id: uuid.UUID,
    client_id: uuid.UUID,
    service_name: str,
    starts_at: datetime,
    *,
    duration_minutes: int = 30,
    tz_name: str = "UTC",
    agent_id: uuid.UUID | None = None,
    contact_id: uuid.UUID | None = None,
    customer_name: str = "",
    notes: str = "",
) -> Booking:
    ends_at = starts_at + timedelta(minutes=duration_minutes)
    conflict = db.scalar(
        select(Booking.id).where(
            Booking.client_id == client_id,
            Booking.status.in_(("confirmed", "rescheduled")),
            Booking.starts_at < ends_at,
            Booking.ends_at > starts_at,
        )
    )
    if conflict:
        raise ValueError("Requested slot is already booked")
    booking = Booking(
        agency_id=agency_id,
        client_id=client_id,
        agent_id=agent_id,
        contact_id=contact_id,
        service_name=service_name.strip()[:180],
        customer_name=customer_name.strip()[:180],
        starts_at=starts_at,
        ends_at=ends_at,
        timezone=tz_name,
        status="confirmed",
        notes=notes.strip(),
    )
    db.add(booking)
    return booking
