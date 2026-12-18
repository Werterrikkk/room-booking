import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.policy import PENDING_TTL
from app.repositories import bookings, users

logger = logging.getLogger(__name__)


async def cleanup(sessions: async_sessionmaker[AsyncSession], interval: float) -> None:
    while True:
        try:
            async with sessions.begin() as db:
                await bookings.cancel_expired(db, datetime.now(UTC) - PENDING_TTL)
                await users.delete_expired_tokens(db)
        except Exception:
            logger.exception("Не удалось обработать истёкшие брони и токены")
        await asyncio.sleep(interval)
