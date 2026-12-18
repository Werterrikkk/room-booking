from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking
from app.policy import PENDING_TTL
from app.repositories.pagination import paginate
from app.schemas import BookingStatus, CreateBookingRequest, Pagination


async def create(
    db: AsyncSession, user_id: int, data: CreateBookingRequest, key: UUID, stale: bool
) -> Booking:
    booking = Booking(
        user_id=user_id, idempotency_key=key, calendar_data_stale=stale, **data.model_dump()
    )
    db.add(booking)
    await db.flush()
    return booking


async def by_key(db: AsyncSession, user_id: int, key: UUID) -> Booking | None:
    return await db.scalar(
        select(Booking).where(Booking.user_id == user_id, Booking.idempotency_key == key)
    )


async def get(db: AsyncSession, booking_id: int, *, lock: bool = False) -> Booking | None:
    return await db.get(Booking, booking_id, with_for_update=lock)


def active_at(now: datetime):
    return or_(
        Booking.status == "confirmed",
        and_(Booking.status == "pending", Booking.created_at > now - PENDING_TTL),
    )


async def count_active(db: AsyncSession, user_id: int, now: datetime) -> int:
    query = (
        select(func.count())
        .select_from(Booking)
        .where(Booking.user_id == user_id, active_at(now), Booking.ends_at > now)
    )
    return await db.scalar(query)


async def room_has_bookings(db: AsyncSession, resource_id: int, now: datetime) -> bool:
    query = select(Booking.id).where(
        Booking.resource_id == resource_id, active_at(now), Booking.ends_at > now
    )
    return await db.scalar(select(query.exists()))


def overlapping(resource_id: int, start: datetime, end: datetime):
    return select(Booking.starts_at, Booking.ends_at).where(
        Booking.resource_id == resource_id,
        Booking.status != "cancelled",
        Booking.starts_at < end,
        Booking.ends_at > start,
    )


async def slot_taken(
    db: AsyncSession, resource_id: int, start: datetime, end: datetime
) -> bool:
    return await db.scalar(select(overlapping(resource_id, start, end).exists()))


async def occupied_intervals(
    db: AsyncSession, resource_id: int, start: datetime, end: datetime, now: datetime
) -> list[tuple[datetime, datetime]]:
    query = (
        overlapping(resource_id, start, end).where(active_at(now)).order_by(Booking.starts_at)
    )
    rows = await db.execute(query)
    return [(row.starts_at, row.ends_at) for row in rows]


async def cancel_expired(
    db: AsyncSession, cutoff: datetime, *, resource_id: int | None = None
) -> None:
    query = (
        update(Booking)
        .where(Booking.status == "pending", Booking.created_at <= cutoff)
        .values(status="cancelled")
    )
    if resource_id is not None:
        query = query.where(Booking.resource_id == resource_id)
    await db.execute(query)


async def list_bookings(
    db: AsyncSession,
    user_id: int,
    limit: int,
    offset: int,
    resource_id: int | None,
    status: BookingStatus | None,
    start: datetime | None,
    end: datetime | None,
    sort: str,
    now: datetime,
) -> tuple[list[Booking], Pagination]:
    query = select(Booking).where(Booking.user_id == user_id)
    if resource_id is not None:
        query = query.where(Booking.resource_id == resource_id)
    if status == "cancelled":
        query = query.where(~active_at(now))
    elif status == "pending":
        query = query.where(Booking.status == "pending", Booking.created_at > now - PENDING_TTL)
    elif status == "confirmed":
        query = query.where(Booking.status == "confirmed")
    if start is not None:
        query = query.where(Booking.starts_at >= start)
    if end is not None:
        query = query.where(Booking.starts_at < end)
    field = {"starts_at": Booking.starts_at, "created_at": Booking.created_at}[
        sort.removeprefix("-")
    ]
    if sort.startswith("-"):
        query = query.order_by(field.desc(), Booking.id.desc())
    else:
        query = query.order_by(field, Booking.id)
    return await paginate(db, query, limit, offset)
