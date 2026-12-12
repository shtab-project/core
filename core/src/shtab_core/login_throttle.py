"""Limits wrong passwords per username, so a password can't be brute-forced."""

import hashlib
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from redis.asyncio import Redis

from shtab_core.exceptions import TooManyRequestsError
from shtab_core.sessions import redis

MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60


def _key(username: str) -> str:
    return "login-failures:" + hashlib.sha256(username.lower().encode()).hexdigest()


@dataclass
class LoginThrottle:
    client: Redis
    limit: int = MAX_FAILURES
    window: int = LOCK_SECONDS

    async def check(self, username: str) -> None:
        failures = int(await self.client.get(_key(username)) or 0)
        if failures >= self.limit:
            raise TooManyRequestsError("Too many failed attempts. Try again later")

    async def fail(self, username: str) -> None:
        key = _key(username)
        if await self.client.incr(key) == 1:
            await self.client.expire(key, self.window)

    async def reset(self, username: str) -> None:
        await self.client.delete(_key(username))


def get_login_throttle() -> LoginThrottle:
    return LoginThrottle(redis)


Throttle = Annotated[LoginThrottle, Depends(get_login_throttle)]
