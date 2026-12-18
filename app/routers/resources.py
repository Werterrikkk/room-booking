from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BeforeValidator

from app.dependencies import CurrentUser, Limit, Offset, resource_service
from app.schemas import (
    AvailabilityResponse,
    CreateResourceRequest,
    EquipmentKind,
    Identifier,
    Resource,
    ResourceList,
)
from app.services.resources import ResourceService


def require_date(value: str) -> str:
    if len(value) != 10 or value[4] != "-" or value[7] != "-":
        raise ValueError("Укажите дату в формате ГГГГ-ММ-ДД")
    return value


router = APIRouter(prefix="/resources")
Service = Annotated[ResourceService, Depends(resource_service)]


@router.get("", operation_id="listResources")
async def list_resources(
    user: CurrentUser,
    service: Service,
    limit: Limit,
    offset: Offset = 0,
    is_active: bool | None = None,
    equipment: Annotated[list[EquipmentKind] | None, Query()] = None,
) -> ResourceList:
    return await service.list_rooms(limit, offset, is_active, equipment or [])


@router.post("", status_code=201, operation_id="createResource")
async def create_resource(
    data: CreateResourceRequest, user: CurrentUser, service: Service, response: Response
) -> Resource:
    room = await service.create(user, data)
    response.headers["Location"] = f"/api/v1/resources/{room.id}"
    return room


@router.get("/{resource_id}", operation_id="getResource")
async def get_resource(
    resource_id: Identifier, user: CurrentUser, service: Service
) -> Resource:
    return await service.get(resource_id)


@router.get("/{resource_id}/availability", operation_id="getResourceAvailability")
async def availability(
    resource_id: Identifier,
    user: CurrentUser,
    service: Service,
    day: Annotated[
        date, BeforeValidator(require_date), Query(alias="date", gt=date.min, lt=date.max)
    ],
) -> AvailabilityResponse:
    return await service.availability(resource_id, day)
