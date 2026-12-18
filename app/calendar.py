import asyncio
import random
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from time import monotonic

import httpx

CACHE_SIZE = 512
DAY_TTL = 24 * 60 * 60
FALLBACK_TTL = 30


@dataclass(frozen=True)
class DayInfo:
    working: bool
    stale: bool = False


@dataclass(frozen=True)
class CachedDay:
    info: DayInfo
    expires_at: float


class Calendar:
    def __init__(self, client: httpx.AsyncClient):
        self._client = client
        self._cache: OrderedDict[date, CachedDay] = OrderedDict()
        self._loading: dict[date, asyncio.Event] = {}

    async def check(self, day: date) -> DayInfo:
        # Если первый запрос отменят, один из ожидающих повторит загрузку.
        while day in self._loading:
            await self._loading[day].wait()

        cached = self._cache.get(day)
        if cached and monotonic() < cached.expires_at:
            self._cache.move_to_end(day)
            return cached.info

        self._loading[day] = asyncio.Event()
        try:
            info = await self._fetch(day)
            self._remember(day, info)
            return info
        finally:
            self._loading.pop(day).set()

    def _remember(self, day: date, info: DayInfo) -> None:
        ttl = FALLBACK_TTL if info.stale else DAY_TTL
        self._cache[day] = CachedDay(info, monotonic() + ttl)
        self._cache.move_to_end(day)
        if len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)

    async def _fetch(self, day: date) -> DayInfo:
        for delay in (0, 0.1, 0.2):
            if delay:
                await asyncio.sleep(delay + random.uniform(0, 0.05))
            try:
                response = await self._client.get(day.strftime("%Y%m%d"))
            except (
                httpx.TimeoutException,
                httpx.NetworkError,
                httpx.RemoteProtocolError,
            ):
                continue
            except httpx.HTTPError:
                break

            if response.is_server_error:
                continue
            value = response.content.strip()
            if response.status_code == 200 and value in (b"0", b"1"):
                return DayInfo(working=value == b"0")
            break

        return DayInfo(working=day.weekday() < 5, stale=True)
