"""Readiness checks for the two stateful dependencies."""

import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass

from fastapi import Response, status
from sqlalchemy import text

from shtab_core.db import get_session_factory
from shtab_core.sessions import redis

TIMEOUT_SECONDS = 1.5


@dataclass(frozen=True)
class Readiness:
    status: str
    postgresql: bool
    redis: bool


async def database_ready() -> bool:
    async with get_session_factory()() as session:
        return await session.scalar(text("SELECT 1")) == 1


async def redis_ready() -> bool:
    return bool(await redis.ping())


async def probe(check: Awaitable[bool]) -> bool:
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            return await check
    except Exception:
        # Keep driver errors and connection strings out of the public response.
        return False


async def health(response: Response) -> Readiness:
    database, cache = await asyncio.gather(
        probe(database_ready()), probe(redis_ready())
    )
    if database and cache:
        return Readiness("ok", database, cache)
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Readiness("unavailable", database, cache)
