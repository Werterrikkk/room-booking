from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.errors import InvalidRequest, Unauthorized
from app.models import User
from app.services.auth import AuthService
from app.services.bookings import BookingService
from app.services.equipment import EquipmentService
from app.services.resources import ResourceService

bearer = HTTPBearer(auto_error=False)


async def auth_service(request: Request) -> AuthService:
    return AuthService(request.app.state.sessions)


async def booking_service(request: Request) -> BookingService:
    return BookingService(request.app.state.sessions, request.app.state.calendar)


async def resource_service(request: Request) -> ResourceService:
    return ResourceService(request.app.state.sessions)


async def equipment_service(request: Request) -> EquipmentService:
    return EquipmentService(request.app.state.sessions)


async def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    auth: Annotated[AuthService, Depends(auth_service)],
) -> User:
    if credentials is None:
        raise Unauthorized()
    return await auth.authenticate(credentials.credentials)


async def idempotency_key(
    key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None,
    legacy: Annotated[UUID | None, Header(alias="X-Idempotency-Key")] = None,
) -> UUID:
    if key and legacy and key != legacy:
        raise InvalidRequest("Переданы разные ключи идемпотентности")
    if not key and not legacy:
        raise InvalidRequest("Укажите заголовок Idempotency-Key")
    return key or legacy


async def page_limit(limit: Annotated[int, Query(ge=1)] = 20) -> int:
    return min(limit, 100)


CurrentUser = Annotated[User, Depends(current_user)]
Limit = Annotated[int, Depends(page_limit)]
Offset = Annotated[int, Query(ge=0, le=2**63 - 1)]
