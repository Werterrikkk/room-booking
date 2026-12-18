from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
)

type BookingStatus = Literal["pending", "confirmed", "cancelled"]
type EquipmentKind = Literal["projector", "whiteboard", "video_conference"]
Identifier = Annotated[int, Field(gt=0, le=2**63 - 1)]


def require_datetime(value: object) -> object:
    if isinstance(value, datetime) or (isinstance(value, str) and "T" in value.upper()):
        return value
    raise ValueError("Ожидается дата и время в формате ISO 8601")


Timestamp = Annotated[
    AwareDatetime,
    BeforeValidator(require_datetime),
    Field(
        gt=datetime.fromisoformat("0001-01-02T00:00Z"),
        lt=datetime.fromisoformat("9999-12-30T00:00Z"),
    ),
]


class TokenRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64, pattern=r"^[^\x00]+$")
    password: SecretStr = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class CreateResourceRequest(BaseModel):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$"
        ),
    ]
    capacity: int = Field(strict=True, ge=1, le=500)
    is_active: bool = Field(default=True, strict=True)


class Resource(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    capacity: int
    is_active: bool
    created_at: datetime


class CreateBookingRequest(BaseModel):
    resource_id: Identifier = Field(strict=True)
    starts_at: Timestamp
    ends_at: Timestamp
    comment: str | None = Field(default=None, max_length=500, pattern=r"^[^\x00]*$")

    @field_validator("starts_at", "ends_at")
    @classmethod
    def to_utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)


class Booking(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resource_id: int
    user_id: int
    starts_at: datetime
    ends_at: datetime
    status: BookingStatus
    comment: str | None
    created_at: datetime
    calendar_data_stale: bool


class Pagination(BaseModel):
    total: int
    limit: int
    offset: int
    has_more: bool


class ResourceList(BaseModel):
    data: list[Resource]
    pagination: Pagination


class BookingList(BaseModel):
    data: list[Booking]
    pagination: Pagination


class AvailabilitySlot(BaseModel):
    starts_at: datetime
    ends_at: datetime


class AvailabilityResponse(BaseModel):
    resource_id: int
    date: date
    slots: list[AvailabilitySlot]


class CreateEquipmentRequest(BaseModel):
    kind: EquipmentKind


class Equipment(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    resource_id: int
    kind: EquipmentKind
    created_at: datetime


class EquipmentList(BaseModel):
    data: list[Equipment]
