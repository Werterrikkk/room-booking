import asyncio
import random
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from time import monotonic
from weakref import WeakValueDictionary

import httpx

CACHE_SIZE = 512
DAY_TTL = 24 * 60 * 60
FALLBACK_TTL = 30


@dataclass(frozen=True)
class DayInfo:
    working: bool
    stale: bool = False


class Calendar:
    def __init__(self, client: httpx.AsyncClient):
        self._client = client
        self._cache: OrderedDict[date, tuple[float, DayInfo]] = OrderedDict()
        # Когда последний запрос к дате завершится, её блокировка освободит память.
        self._locks: WeakValueDictionary[date, asyncio.Lock] = WeakValueDictionary()

    async def check(self, day: date) -> DayInfo:
        lock = self._locks.setdefault(day, asyncio.Lock())
        async with lock:
            cached = self._cache.get(day)
            if cached:
                expires_at, info = cached
                if monotonic() < expires_at:
                    self._cache.move_to_end(day)
                    return info

            info = await self._fetch(day)
            ttl = FALLBACK_TTL if info.stale else DAY_TTL
            self._cache[day] = (monotonic() + ttl, info)
            self._cache.move_to_end(day)
            if len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
            return info

    async def _fetch(self, day: date) -> DayInfo:
        for attempt in range(3):
            if attempt:
                delay = 0.1 * 2 ** (attempt - 1) + random.uniform(0, 0.05)
                await asyncio.sleep(delay)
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
