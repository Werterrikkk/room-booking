from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AccessToken, User


async def by_name(db: AsyncSession, username: str) -> User | None:
    return await db.scalar(select(User).where(User.username == username))


async def by_token(db: AsyncSession, digest: str) -> User | None:
    query = (
        select(User)
        .join(AccessToken)
        .where(AccessToken.digest == digest, AccessToken.expires_at > func.now())
    )
    return await db.scalar(query)


async def issue_token(
    db: AsyncSession, user_id: int, digest: str, expires_at: datetime
) -> None:
    db.add(AccessToken(user_id=user_id, digest=digest, expires_at=expires_at))


async def delete_expired_tokens(db: AsyncSession) -> None:
    await db.execute(delete(AccessToken).where(AccessToken.expires_at <= func.now()))


async def lock_user(db: AsyncSession, user_id: int) -> None:
    await db.execute(select(User.id).where(User.id == user_id).with_for_update())
