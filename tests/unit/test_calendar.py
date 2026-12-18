import asyncio
from datetime import date, timedelta

import httpx
import pytest

from app import calendar
from app.calendar import Calendar, DayInfo

pytestmark = pytest.mark.asyncio

MONDAY = date(2026, 9, 7)
SATURDAY = date(2026, 9, 12)


def mock_client(handler):
    return httpx.AsyncClient(
        base_url="http://calendar.test/", transport=httpx.MockTransport(handler)
    )


async def test_concurrent_checks_share_one_call_per_day():
    paths = []

    async def handler(request):
        paths.append(request.url.path)
        await asyncio.sleep(0)
        return httpx.Response(200, text="1" if request.url.path == "/20260907" else "0")

    async with mock_client(handler) as client:
        service = Calendar(client)
        days = [MONDAY, SATURDAY] * 5
        results = await asyncio.gather(*(service.check(day) for day in days))

    assert results == [DayInfo(working=False), DayInfo(working=True)] * 5
    assert sorted(paths) == ["/20260907", "/20260912"]


async def test_slow_day_does_not_block_another_date():
    started = asyncio.Event()
    release = asyncio.Event()

    async def handler(request):
        if request.url.path == "/20260907":
            started.set()
            await release.wait()
        return httpx.Response(200, text="0")

    async with mock_client(handler) as client:
        service = Calendar(client)
        monday = asyncio.create_task(service.check(MONDAY))
        try:
            async with asyncio.timeout(2):
                await started.wait()
                assert await service.check(SATURDAY) == DayInfo(working=True)
        finally:
            release.set()
            await monday


async def test_waiter_can_retry_if_first_request_is_cancelled():
    started = asyncio.Event()
    calls = 0

    async def handler(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            started.set()
            await asyncio.Event().wait()
        return httpx.Response(200, text="1")

    async with mock_client(handler) as client, asyncio.timeout(2):
        service = Calendar(client)
        first = asyncio.create_task(service.check(MONDAY))
        await started.wait()
        second = asyncio.create_task(service.check(MONDAY))
        await asyncio.sleep(0)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert await second == DayInfo(working=False)
        assert await service.check(MONDAY) == DayInfo(working=False)
    assert calls == 2


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ConnectError, httpx.ReadError])
async def test_retry_after_network_failure_and_5xx(error):
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise error("connection lost")
        if calls == 2:
            return httpx.Response(503)
        return httpx.Response(200, text="0\n")

    async with mock_client(handler) as client:
        assert await Calendar(client).check(SATURDAY) == DayInfo(working=True)
    assert calls == 3


@pytest.mark.parametrize("code, text", [(404, "0"), (200, "100"), (200, "oops")])
async def test_client_error_or_invalid_reply_is_not_retried(code, text):
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(code, text=text)

    async with mock_client(handler) as client:
        assert await Calendar(client).check(SATURDAY) == DayInfo(working=False, stale=True)
    assert calls == 1


async def test_fallback_is_cached_briefly_then_calendar_is_checked_again(monkeypatch):
    now = 0
    monkeypatch.setattr(calendar, "monotonic", lambda: now)
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        if calls <= 3:
            return httpx.Response(500)
        return httpx.Response(200, text="1")

    async with mock_client(handler) as client:
        service = Calendar(client)
        assert await service.check(MONDAY) == DayInfo(working=True, stale=True)
        now = 29
        assert await service.check(MONDAY) == DayInfo(working=True, stale=True)
        assert calls == 3
        now = 30
        assert await service.check(MONDAY) == DayInfo(working=False)
        assert calls == 4


async def test_cache_evicts_least_recently_used_day(monkeypatch):
    monkeypatch.setattr(calendar, "CACHE_SIZE", 2)
    paths = []

    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(200, text="0")

    async with mock_client(handler) as client:
        service = Calendar(client)
        for offset in (0, 1, 0, 2, 0, 1):
            await service.check(MONDAY + timedelta(days=offset))

    assert paths == ["/20260907", "/20260908", "/20260909", "/20260908"]
