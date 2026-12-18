from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import models, schemas
from app.errors import Conflict, NotFound
from app.repositories import bookings, equipment
from app.services.auth import require_admin
from app.services.resources import require_active, require_room


async def require_item(
    db: AsyncSession, resource_id: int, equipment_id: int
) -> models.Equipment:
    item = await equipment.get(db, resource_id, equipment_id)
    if item is None:
        raise NotFound("В этой переговорке нет такого оборудования")
    return item


@dataclass
class EquipmentService:
    sessions: async_sessionmaker[AsyncSession]

    async def list_items(self, resource_id: int) -> schemas.EquipmentList:
        async with self.sessions() as db:
            await require_room(db, resource_id)
            return schemas.EquipmentList(data=await equipment.for_room(db, resource_id))

    async def get(self, resource_id: int, equipment_id: int) -> schemas.Equipment:
        async with self.sessions() as db:
            item = await require_item(db, resource_id, equipment_id)
            return schemas.Equipment.model_validate(item)

    async def add(
        self, user: models.User, resource_id: int, data: schemas.CreateEquipmentRequest
    ) -> schemas.Equipment:
        require_admin(user)
        async with self.sessions.begin() as db:
            room = await require_room(db, resource_id, lock=True)
            require_active(room)
            existing = await equipment.for_room(db, resource_id)
            if any(item.kind == data.kind for item in existing):
                raise Conflict("EQUIPMENT_EXISTS", "Такое оборудование уже есть в переговорке")
            item = await equipment.add(db, resource_id, data.kind)
            return schemas.Equipment.model_validate(item)

    async def remove(self, user: models.User, resource_id: int, equipment_id: int) -> None:
        require_admin(user)
        async with self.sessions.begin() as db:
            await require_room(db, resource_id, lock=True)
            item = await require_item(db, resource_id, equipment_id)
            if await bookings.room_has_bookings(db, resource_id, datetime.now(UTC)):
                raise Conflict(
                    "EQUIPMENT_IN_USE",
                    "Переговорка забронирована, оборудование пока нужно оставить",
                )
            await equipment.remove(db, item)
