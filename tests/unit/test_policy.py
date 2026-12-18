from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app import models
from app.errors import RuleViolation
from app.policy import validate_interval
from app.schemas import CreateBookingRequest
from app.services.bookings import current_response

NOW = datetime(2026, 9, 7, 9, tzinfo=UTC)


@pytest.mark.parametrize("duration", [15, 17, 480])
def test_valid_duration_includes_both_limits(duration):
    start = NOW + timedelta(minutes=15)
    data = CreateBookingRequest(
        resource_id=1, starts_at=start, ends_at=start + timedelta(minutes=duration)
    )
    validate_interval(data, NOW)


@pytest.mark.parametrize("delta", [timedelta(), timedelta(minutes=15, microseconds=1)])
def test_start_must_be_future_and_aligned(delta):
    start = NOW + delta
    data = CreateBookingRequest(
        resource_id=1, starts_at=start, ends_at=start + timedelta(hours=1)
    )
    with pytest.raises(RuleViolation) as err:
        validate_interval(data, NOW)
    assert err.value.details[0]["field"] == "starts_at"


def test_pending_expires_exactly_at_deadline_even_between_cleanup_runs():
    booking = models.Booking(
        id=1,
        user_id=1,
        resource_id=1,
        idempotency_key=uuid4(),
        status="pending",
        starts_at=NOW + timedelta(hours=1),
        ends_at=NOW + timedelta(hours=2),
        created_at=NOW,
        calendar_data_stale=False,
    )
    deadline = NOW + timedelta(minutes=15)
    assert current_response(booking, deadline - timedelta(microseconds=1)).status == "pending"
    assert current_response(booking, deadline).status == "cancelled"
    booking.status = "confirmed"
    assert current_response(booking, deadline).status == "confirmed"
