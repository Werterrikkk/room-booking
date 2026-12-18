import asyncio

import pytest

from tests.acceptance.conftest import assert_error_shape, idem

pytestmark = pytest.mark.asyncio


@pytest.fixture
def equipment_url(resource):
    return f"/resources/{resource['id']}/equipment"


async def add_equipment(admin, url, kind="projector"):
    response = await admin.post(url, json={"kind": kind})
    assert response.status_code == 201, response.text
    return response.json()


async def test_employee_sees_equipment_added_by_admin(admin, alice, resource, equipment_url):
    response = await admin.post(equipment_url, json={"kind": "video_conference"})
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["resource_id"] == resource["id"]
    assert item["kind"] == "video_conference"
    assert item["created_at"]
    assert response.headers["Location"].endswith(f"{equipment_url}/{item['id']}")

    listing = await alice.get(equipment_url)
    assert listing.status_code == 200
    assert listing.json() == {"data": [item]}


async def test_reading_equipment_requires_auth(anon, equipment_url):
    response = await anon.get(equipment_url)
    assert response.status_code == 401
    assert_error_shape(response.json())


async def test_employee_cannot_add_or_remove_equipment(admin, alice, equipment_url):
    item = await add_equipment(admin, equipment_url)
    created = await alice.post(equipment_url, json={"kind": "whiteboard"})
    deleted = await alice.delete(f"{equipment_url}/{item['id']}")
    for response in (created, deleted):
        assert response.status_code == 403
        assert_error_shape(response.json(), "FORBIDDEN")
    listing = await alice.get(equipment_url)
    assert listing.json()["data"] == [item]


async def test_unknown_equipment_kind_is_rejected(admin, equipment_url):
    response = await admin.post(equipment_url, json={"kind": "printer"})
    assert response.status_code == 422
    assert_error_shape(response.json(), "VALIDATION_ERROR")
    assert response.json()["error"]["details"][0]["field"] == "kind"


async def test_two_simultaneous_additions_of_same_kind(admin, equipment_url):
    responses = await asyncio.gather(
        admin.post(equipment_url, json={"kind": "projector"}),
        admin.post(equipment_url, json={"kind": "projector"}),
    )
    created, conflict = sorted(responses, key=lambda response: response.status_code)
    assert created.status_code == 201
    assert conflict.status_code == 409
    assert_error_shape(conflict.json(), "EQUIPMENT_EXISTS")
    listing = await admin.get(equipment_url)
    assert listing.json()["data"] == [created.json()]


async def test_inactive_room_rejects_equipment(admin, inactive_resource):
    url = f"/resources/{inactive_resource['id']}/equipment"
    response = await admin.post(url, json={"kind": "whiteboard"})
    assert response.status_code == 409
    assert_error_shape(response.json(), "RESOURCE_INACTIVE")


@pytest.mark.parametrize("confirm", [False, True], ids=["pending", "confirmed"])
async def test_removal_requires_cancelling_booking(
    admin, alice, equipment_url, booking_payload, confirm
):
    item = await add_equipment(admin, equipment_url)
    item_url = f"{equipment_url}/{item['id']}"
    booking = await alice.post("/bookings", json=booking_payload, headers=idem())
    assert booking.status_code == 201, booking.text
    path = f"/bookings/{booking.json()['id']}"
    if confirm:
        confirmed = await alice.post(f"{path}/confirm")
        confirmed.raise_for_status()

    blocked = await admin.delete(item_url)
    assert blocked.status_code == 409
    assert_error_shape(blocked.json(), "EQUIPMENT_IN_USE")

    cancelled = await alice.post(f"{path}/cancel")
    cancelled.raise_for_status()
    deleted = await admin.delete(item_url)
    assert deleted.status_code == 204
    assert deleted.content == b""
    listing = await alice.get(equipment_url)
    assert listing.json()["data"] == []


async def test_filter_requires_every_requested_kind(admin, alice, equipment_url):
    kinds = ["projector", "whiteboard"]

    async def matching_rooms(equipment):
        params = {"equipment": equipment, "is_active": True, "limit": 1}
        response = await alice.get("/resources", params=params)
        assert response.status_code == 200, response.text
        return response.json()

    before = await matching_rooms(kinds)
    total = before["pagination"]["total"]
    await add_equipment(admin, equipment_url, "projector")
    for order in (kinds, kinds[::-1]):
        partial = await matching_rooms(order)
        assert partial["pagination"]["total"] == total

    await add_equipment(admin, equipment_url, "whiteboard")
    complete = await matching_rooms(kinds)
    assert len(complete["data"]) == 1
    assert complete["pagination"] == {
        "total": total + 1,
        "limit": 1,
        "offset": 0,
        "has_more": total > 0,
    }


async def test_item_belongs_to_room_in_path(admin, alice, equipment_url, inactive_resource):
    item = await add_equipment(admin, equipment_url)
    correct = await alice.get(f"{equipment_url}/{item['id']}")
    assert correct.status_code == 200
    assert correct.json() == item
    wrong_url = f"/resources/{inactive_resource['id']}/equipment/{item['id']}"
    for response in (await alice.get(wrong_url), await admin.delete(wrong_url)):
        assert response.status_code == 404
        assert_error_shape(response.json(), "NOT_FOUND")
