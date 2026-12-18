from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Equipment, Resource
from app.repositories.pagination import paginate
from app.schemas import CreateResourceRequest, EquipmentKind, Pagination


async def create(db: AsyncSession, data: CreateResourceRequest) -> Resource:
    resource = Resource(**data.model_dump())
    db.add(resource)
    await db.flush()
    return resource


async def get(db: AsyncSession, resource_id: int, *, lock: bool = False) -> Resource | None:
    return await db.get(Resource, resource_id, with_for_update=lock)


async def list_resources(
    db: AsyncSession,
    limit: int,
    offset: int,
    is_active: bool | None,
    equipment: list[EquipmentKind],
) -> tuple[list[Resource], Pagination]:
    query = select(Resource).order_by(Resource.id)
    if is_active is not None:
        query = query.where(Resource.is_active == is_active)
    for kind in sorted(set(equipment)):
        has_kind = select(Equipment.id).where(
            Equipment.resource_id == Resource.id, Equipment.kind == kind
        )
        query = query.where(has_kind.exists())
    return await paginate(db, query, limit, offset)
