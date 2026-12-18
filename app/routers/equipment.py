from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.dependencies import CurrentUser, equipment_service
from app.schemas import CreateEquipmentRequest, Equipment, EquipmentList, Identifier
from app.services.equipment import EquipmentService

router = APIRouter(prefix="/resources/{resource_id}/equipment")
Service = Annotated[EquipmentService, Depends(equipment_service)]


@router.get("", operation_id="listEquipment")
async def list_equipment(
    resource_id: Identifier, user: CurrentUser, service: Service
) -> EquipmentList:
    return await service.list_items(resource_id)


@router.post("", status_code=201, operation_id="addEquipment")
async def add_equipment(
    resource_id: Identifier,
    data: CreateEquipmentRequest,
    user: CurrentUser,
    service: Service,
    response: Response,
) -> Equipment:
    item = await service.add(user, resource_id, data)
    response.headers["Location"] = f"/api/v1/resources/{resource_id}/equipment/{item.id}"
    return item


@router.get("/{equipment_id}", operation_id="getEquipment")
async def get_equipment(
    resource_id: Identifier, equipment_id: Identifier, user: CurrentUser, service: Service
) -> Equipment:
    return await service.get(resource_id, equipment_id)


@router.delete("/{equipment_id}", status_code=204, operation_id="removeEquipment")
async def remove_equipment(
    resource_id: Identifier, equipment_id: Identifier, user: CurrentUser, service: Service
) -> None:
    await service.remove(user, resource_id, equipment_id)
