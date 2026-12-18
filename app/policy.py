from datetime import datetime, timedelta, timezone

from app import schemas
from app.errors import RuleViolation

MSK = timezone(timedelta(hours=3))
PENDING_TTL = timedelta(minutes=15)
ACTIVE_LIMIT = 5


def validate_interval(data: schemas.CreateBookingRequest, now: datetime) -> None:
    start = data.starts_at.astimezone(MSK)
    if start <= now:
        raise RuleViolation("starts_at", "Бронировать можно только на будущее")
    if start.minute % 15 or start.second or start.microsecond:
        raise RuleViolation("starts_at", "Начало должно совпадать с четвертью часа")
    if not timedelta(minutes=15) <= data.ends_at - start <= timedelta(hours=8):
        raise RuleViolation("ends_at", "Встреча должна длиться от 15 минут до 8 часов")
