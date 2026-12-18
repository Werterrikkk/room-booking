import asyncio
from datetime import datetime, time, timedelta

import pytest

from tests.acceptance.conftest import (
    MSK,
    assert_error_shape,
    idem,
    next_working_day,
    slot,
)

pytestmark = pytest.mark.asyncio


async def create_booking(client, payload, headers=None):
    response = await client.post("/bookings", json=payload, headers=headers or idem())
    assert response.status_code == 201, response.text
    return response.json()


async def test_concurrent_retries_create_one_booking(alice, booking_payload):
    key = idem()
    attempts = [create_booking(alice, booking_payload, key) for _ in range(4)]
    results = await asyncio.gather(*attempts)
    assert all(booking == results[0] for booking in results)
    page = await alice.get("/bookings", params={"resource_id": booking_payload["resource_id"]})
    assert page.json()["pagination"]["total"] == 1


async def test_concurrent_different_payloads_with_one_key(alice, resource):
    key = idem()
    responses = await asyncio.gather(
        alice.post("/bookings", json=slot(resource["id"], hour=9), headers=key),
        alice.post("/bookings", json=slot(resource["id"], hour=11), headers=key),
    )
    created, conflict = sorted(responses, key=lambda response: response.status_code)
    assert created.status_code == 201
    assert conflict.status_code == 409
    assert_error_shape(conflict.json(), "IDEMPOTENCY_MISMATCH")


async def test_same_key_for_two_users_still_competes_for_the_slot(alice, bob, booking_payload):
    key = idem()
    first, second = await asyncio.gather(
        alice.post("/bookings", json=booking_payload, headers=key),
        bob.post("/bookings", json=booking_payload, headers=key),
    )
    try:
        assert sorted([first.status_code, second.status_code]) == [201, 409]
        conflict = first if first.status_code == 409 else second
        assert_error_shape(conflict.json(), "SLOT_TAKEN")
    finally:
        if second.status_code == 201:
            cancelled = await bob.post(f"/bookings/{second.json()['id']}/cancel")
            cancelled.raise_for_status()


async def test_concurrent_requests_respect_user_limit(alice, resource):
    attempts = [
        alice.post("/bookings", json=slot(resource["id"], hour=hour), headers=idem())
        for hour in range(9, 15)
    ]
    responses = await asyncio.gather(*attempts)
    codes = [response.status_code for response in responses]
    assert codes.count(201) == 5
    assert codes.count(409) == 1
    conflict = next(response for response in responses if response.status_code == 409)
    assert_error_shape(conflict.json(), "BOOKING_LIMIT_REACHED")


async def test_replay_after_confirmation_does_not_change_current_state(alice, booking_payload):
    key = idem()
    original = await create_booking(alice, booking_payload, key)
    path = f"/bookings/{original['id']}"
    confirmed = await alice.post(f"{path}/confirm")
    assert confirmed.status_code == 200

    assert await create_booking(alice, booking_payload, key) == original
    current = await alice.get(path)
    assert current.json()["status"] == "confirmed"


async def test_other_user_cannot_see_or_confirm_booking(alice, bob, booking_payload):
    booking = await create_booking(alice, booking_payload)
    path = f"/bookings/{booking['id']}"
    for response in (await bob.get(path), await bob.post(f"{path}/confirm")):
        assert response.status_code == 403
        assert_error_shape(response.json(), "FORBIDDEN")
    page = await bob.get("/bookings", params={"resource_id": booking["resource_id"]})
    assert page.json()["data"] == []
    assert page.json()["pagination"]["total"] == 0


async def test_start_time_filter_is_half_open_and_results_are_sorted(alice, resource):
    day = next_working_day()
    bookings = {}
    for hour in (9, 10, 11, 12):
        bookings[hour] = await create_booking(alice, slot(resource["id"], hour=hour, day=day))

    params = {
        "resource_id": resource["id"],
        "from": bookings[10]["starts_at"],
        "to": bookings[12]["starts_at"],
        "sort": "-starts_at",
    }
    page = await alice.get("/bookings", params=params)
    assert page.status_code == 200
    assert page.json()["pagination"]["total"] == 2
    assert [b["id"] for b in page.json()["data"]] == [
        bookings[11]["id"],
        bookings[10]["id"],
    ]


async def test_overnight_booking_blocks_first_hour_of_next_day(alice, bob, resource):
    day = next_working_day()
    monday = day + timedelta(days=(-day.weekday()) % 7)
    tuesday = monday + timedelta(days=1)
    await create_booking(alice, slot(resource["id"], hour=23, minutes=120, day=monday))
    await create_booking(alice, slot(resource["id"], hour=10, day=tuesday))

    response = await bob.get(
        f"/resources/{resource['id']}/availability",
        params={"date": tuesday.isoformat()},
    )
    assert response.status_code == 200
    intervals = [
        (
            datetime.fromisoformat(item["starts_at"]),
            datetime.fromisoformat(item["ends_at"]),
        )
        for item in response.json()["slots"]
    ]
    midnight = datetime.combine(tuesday, time.min, tzinfo=MSK)
    assert intervals == [
        (midnight + timedelta(hours=1), midnight + timedelta(hours=10)),
        (midnight + timedelta(hours=11), midnight + timedelta(days=1)),
    ]


@pytest.mark.parametrize(("minutes", "expected"), [(60, 201), (61, 422)])
async def test_friday_booking_may_end_at_but_not_after_midnight(
    alice, resource, minutes, expected
):
    day = next_working_day()
    friday = day + timedelta(days=4 - day.weekday())
    payload = slot(resource["id"], hour=23, minutes=minutes, day=friday)
    response = await alice.post("/bookings", json=payload, headers=idem())
    assert response.status_code == expected, response.text
    if expected == 422:
        assert_error_shape(response.json(), "NON_WORKING_DAY")


async def test_authentication_precedes_idempotency_validation(anon):
    response = await anon.post("/bookings", json={})
    assert response.status_code == 401
    assert_error_shape(response.json(), "UNAUTHORIZED")


async def test_legacy_header_and_equivalent_utc_time_replay_original(alice, booking_payload):
    key = idem()
    alias = {"X-Idempotency-Key": key["Idempotency-Key"]}
    created = await create_booking(alice, booking_payload, alias)
    utc_payload = dict(
        booking_payload, starts_at=created["starts_at"], ends_at=created["ends_at"]
    )
    assert await create_booking(alice, utc_payload, key) == created
    conflicting = await alice.post("/bookings", json=booking_payload, headers=alias | idem())
    assert conflicting.status_code == 400
    assert_error_shape(conflicting.json(), "INVALID_REQUEST")


@pytest.mark.parametrize("value", ["0", "2001-01-01T00:00:00", "2026-02-29"])
async def test_availability_rejects_invalid_calendar_date(alice, resource, value):
    response = await alice.get(
        f"/resources/{resource['id']}/availability", params={"date": value}
    )
    assert response.status_code == 422
    assert_error_shape(response.json(), "VALIDATION_ERROR")
    assert response.json()["error"]["details"][0]["field"] == "date"
