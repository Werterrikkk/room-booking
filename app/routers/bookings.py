from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.dependencies import CurrentUser, Limit, Offset, booking_service, idempotency_key
from app.schemas import (
    Booking,
    BookingList,
    BookingStatus,
    CreateBookingRequest,
    Identifier,
    Timestamp,
)
from app.services.bookings import BookingService

router = APIRouter(prefix="/bookings")
Service = Annotated[BookingService, Depends(booking_service)]


@router.post("", status_code=201, operation_id="createBooking")
async def create_booking(
    data: CreateBookingRequest,
    user: CurrentUser,
    key: Annotated[UUID, Depends(idempotency_key)],
    service: Service,
    response: Response,
) -> Booking:
    booking = await service.create(user.id, data, key)
    response.headers["Location"] = f"/api/v1/bookings/{booking.id}"
    return booking


@router.get("", operation_id="listBookings")
async def list_bookings(
    user: CurrentUser,
    service: Service,
    limit: Limit,
    offset: Offset = 0,
    resource_id: Annotated[int | None, Query(ge=-(2**63), le=2**63 - 1)] = None,
    status: BookingStatus | None = None,
    start: Annotated[Timestamp | None, Query(alias="from")] = None,
    end: Annotated[Timestamp | None, Query(alias="to")] = None,
    sort: str = "starts_at",
) -> BookingList:
    return await service.list_bookings(
        user.id, limit, offset, resource_id, status, start, end, sort
    )


@router.get("/{booking_id}", operation_id="getBooking")
async def get_booking(booking_id: Identifier, user: CurrentUser, service: Service) -> Booking:
    return await service.get(user.id, booking_id)


@router.post("/{booking_id}/confirm", operation_id="confirmBooking")
async def confirm_booking(
    booking_id: Identifier, user: CurrentUser, service: Service
) -> Booking:
    return await service.change_state(user.id, booking_id, "confirmed")


@router.post("/{booking_id}/cancel", operation_id="cancelBooking")
async def cancel_booking(
    booking_id: Identifier, user: CurrentUser, service: Service
) -> Booking:
    return await service.change_state(user.id, booking_id, "cancelled")
