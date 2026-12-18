from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import models, schemas
from app.calendar import Calendar
from app.errors import Conflict, Forbidden, InvalidRequest, NotFound, RuleViolation
from app.policy import ACTIVE_LIMIT, MSK, PENDING_TTL, validate_interval
from app.repositories import bookings, users
from app.services.resources import require_active, require_room


def current_response(booking: models.Booking, now: datetime) -> schemas.Booking:
    result = schemas.Booking.model_validate(booking)
    if result.status == "pending" and result.created_at <= now - PENDING_TTL:
        result.status = "cancelled"
    return result


async def check_calendar(calendar: Calendar, data: schemas.CreateBookingRequest) -> bool:
    first = data.starts_at.astimezone(MSK).date()
    # Полночь в правой границе не занимает ни минуты следующих суток.
    last = (data.ends_at.astimezone(MSK) - timedelta(microseconds=1)).date()
    stale = False
    for day in sorted({first, last}):
        info = await calendar.check(day)
        if not info.working:
            field = "starts_at" if day == first else "ends_at"
            raise RuleViolation(field, f"{day:%d.%m.%Y} — нерабочий день", "NON_WORKING_DAY")
        stale = stale or info.stale
    return stale


def original_response(
    booking: models.Booking, data: schemas.CreateBookingRequest
) -> schemas.Booking:
    original = schemas.CreateBookingRequest.model_validate(booking, from_attributes=True)
    if original != data:
        raise Conflict("IDEMPOTENCY_MISMATCH", "С этим ключом уже создана другая бронь")
    # После создания изменяется только статус. Повтор POST возвращает исходный ответ.
    return schemas.Booking.model_validate(booking).model_copy(update={"status": "pending"})


async def owned_booking(
    db: AsyncSession, user_id: int, booking_id: int, *, lock: bool = False
) -> models.Booking:
    booking = await bookings.get(db, booking_id, lock=lock)
    if booking is None:
        raise NotFound("Бронь не найдена")
    if booking.user_id != user_id:
        raise Forbidden("Операция доступна только владельцу брони")
    return booking


@dataclass
class BookingService:
    sessions: async_sessionmaker[AsyncSession]
    calendar: Calendar

    async def create(
        self, user_id: int, data: schemas.CreateBookingRequest, key: UUID
    ) -> schemas.Booking:
        async with self.sessions() as db:
            previous = await bookings.by_key(db, user_id, key)
            if previous:
                return original_response(previous, data)

        validate_interval(data, datetime.now(UTC))
        stale = await check_calendar(self.calendar, data)
        try:
            async with self.sessions.begin() as db:
                # Сначала пользователь (лимит и ключ), затем комната (включая её оснащение).
                await users.lock_user(db, user_id)
                previous = await bookings.by_key(db, user_id, key)
                if previous:
                    return original_response(previous, data)
                room = await require_room(db, data.resource_id, lock=True)
                require_active(room)
                now = datetime.now(UTC)
                validate_interval(data, now)
                await bookings.cancel_expired(db, now - PENDING_TTL, resource_id=room.id)
                if await bookings.slot_taken(db, room.id, data.starts_at, data.ends_at):
                    raise Conflict("SLOT_TAKEN", "Это время уже занято")
                if await bookings.count_active(db, user_id, now) >= ACTIVE_LIMIT:
                    raise Conflict("BOOKING_LIMIT_REACHED", "Уже есть пять активных броней")
                booking = await bookings.create(db, user_id, data, key, stale)
                return schemas.Booking.model_validate(booking)
        except IntegrityError as exc:
            if getattr(exc.orig, "sqlstate", None) == "23P01":
                raise Conflict("SLOT_TAKEN", "Это время уже занято") from exc
            raise

    async def get(self, user_id: int, booking_id: int) -> schemas.Booking:
        async with self.sessions() as db:
            booking = await owned_booking(db, user_id, booking_id)
            return current_response(booking, datetime.now(UTC))

    async def change_state(
        self, user_id: int, booking_id: int, target: Literal["confirmed", "cancelled"]
    ) -> schemas.Booking:
        async with self.sessions.begin() as db:
            booking = await owned_booking(db, user_id, booking_id, lock=True)
            now = datetime.now(UTC)
            if booking.status == "pending" and booking.created_at <= now - PENDING_TTL:
                booking.status = "cancelled"
            elif booking.status == "pending" or (
                booking.status == "confirmed" and target == "cancelled"
            ):
                booking.status = target
                return schemas.Booking.model_validate(booking)
        # Отмена просроченной брони должна сохраниться даже при отказе в подтверждении.
        raise Conflict(
            "INVALID_STATE", "Текущий статус брони не позволяет выполнить эту операцию"
        )

    async def list_bookings(
        self,
        user_id: int,
        limit: int,
        offset: int,
        resource_id: int | None,
        status: schemas.BookingStatus | None,
        start: datetime | None,
        end: datetime | None,
        sort: str,
    ) -> schemas.Page[schemas.Booking]:
        if sort not in {"starts_at", "-starts_at", "created_at", "-created_at"}:
            raise InvalidRequest("Недопустимое значение параметра sort")
        if start is not None and end is not None and start > end:
            raise InvalidRequest("Параметр from должен быть не позже to")
        async with self.sessions() as db:
            now = datetime.now(UTC)
            rows, pagination = await bookings.list_bookings(
                db, user_id, limit, offset, resource_id, status, start, end, sort, now
            )
            return schemas.Page[schemas.Booking](
                data=[current_response(row, now) for row in rows], pagination=pagination
            )
