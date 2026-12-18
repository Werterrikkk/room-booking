from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import models, schemas
from app.errors import Conflict, NotFound
from app.policy import MSK
from app.repositories import bookings, resources
from app.services.auth import require_admin


async def require_room(
    db: AsyncSession, resource_id: int, *, lock: bool = False
) -> models.Resource:
    room = await resources.get(db, resource_id, lock=lock)
    if room is None:
        raise NotFound("Переговорка не найдена")
    return room


def require_active(room: models.Resource) -> None:
    if not room.is_active:
        raise Conflict("RESOURCE_INACTIVE", "Переговорка неактивна")


def free_intervals(
    start: datetime, end: datetime, occupied: list[tuple[datetime, datetime]]
) -> list[schemas.AvailabilitySlot]:
    """Занятые отрезки отсортированы по началу и могут выходить за границы суток."""
    slots = []
    cursor = start
    for left, right in occupied:
        if left > cursor:
            slots.append(schemas.AvailabilitySlot(starts_at=cursor, ends_at=left))
        cursor = max(cursor, right)
    if cursor < end:
        slots.append(schemas.AvailabilitySlot(starts_at=cursor, ends_at=end))
    return slots


@dataclass
class ResourceService:
    sessions: async_sessionmaker[AsyncSession]

    async def create(
        self, user: models.User, data: schemas.CreateResourceRequest
    ) -> schemas.Resource:
        require_admin(user)
        async with self.sessions.begin() as db:
            room = await resources.create(db, data)
            return schemas.Resource.model_validate(room)

    async def get(self, resource_id: int) -> schemas.Resource:
        async with self.sessions() as db:
            return schemas.Resource.model_validate(await require_room(db, resource_id))

    async def list_rooms(
        self,
        limit: int,
        offset: int,
        is_active: bool | None,
        equipment: list[schemas.EquipmentKind],
    ) -> schemas.Page[schemas.Resource]:
        async with self.sessions() as db:
            rooms, pagination = await resources.list_resources(
                db, limit, offset, is_active, equipment
            )
            return schemas.Page[schemas.Resource](data=rooms, pagination=pagination)

    async def availability(self, resource_id: int, day: date) -> schemas.AvailabilityResponse:
        start = datetime.combine(day, time.min, tzinfo=MSK)
        end = start + timedelta(days=1)
        async with self.sessions() as db:
            room = await require_room(db, resource_id)
            slots = []
            if room.is_active:
                occupied = await bookings.occupied_intervals(
                    db, resource_id, start, end, datetime.now(UTC)
                )
                slots = free_intervals(start, end, occupied)
            return schemas.AvailabilityResponse(resource_id=resource_id, date=day, slots=slots)
