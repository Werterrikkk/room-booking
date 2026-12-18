from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Equipment
from app.schemas import EquipmentKind


async def for_room(db: AsyncSession, resource_id: int) -> list[Equipment]:
    query = select(Equipment).where(Equipment.resource_id == resource_id).order_by(Equipment.id)
    return list(await db.scalars(query))


async def get(db: AsyncSession, resource_id: int, equipment_id: int) -> Equipment | None:
    return await db.scalar(
        select(Equipment).where(
            Equipment.resource_id == resource_id, Equipment.id == equipment_id
        )
    )


async def add(db: AsyncSession, resource_id: int, kind: EquipmentKind) -> Equipment:
    item = Equipment(resource_id=resource_id, kind=kind)
    db.add(item)
    await db.flush()
    return item


async def remove(db: AsyncSession, item: Equipment) -> None:
    await db.delete(item)
