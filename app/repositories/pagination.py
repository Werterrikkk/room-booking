from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas import Pagination


async def paginate[T](
    db: AsyncSession, query: Select[tuple[T]], limit: int, offset: int
) -> tuple[list[T], Pagination]:
    # Подсчёт и чтение страницы должны видеть один и тот же снимок данных.
    await db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
    total = await db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    data = await db.scalars(query.limit(limit).offset(offset))
    return list(data), Pagination(
        total=total, limit=limit, offset=offset, has_more=offset + limit < total
    )
