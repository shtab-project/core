"""In-memory stand-ins shared by the unit tests."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from shtab_core.constants import ACCESS_COOKIE, REFRESH_COOKIE, REFRESH_COOKIE_PATH
from shtab_core.models import User
from shtab_core.tokens import issue_pair
from shtab_core.uow import UnitOfWork


def seconds(ex: int | timedelta) -> int:
    return int(ex.total_seconds()) if isinstance(ex, timedelta) else ex


@dataclass
class FakeRedis:
    """The subset of redis.asyncio.Redis used by the session and token stores."""

    values: dict[str, Any] = field(default_factory=dict)
    ttls: dict[str, int] = field(default_factory=dict)

    async def set(self, key, value, ex=None):
        self.values[key] = value
        if ex:
            self.ttls[key] = seconds(ex)

    async def get(self, key):
        return self.values.get(key)

    async def mget(self, *keys):
        return [self.values.get(key) for key in keys]

    async def getdel(self, key):
        self.ttls.pop(key, None)
        return self.values.pop(key, None)

    async def incr(self, key):
        self.values[key] = int(self.values.get(key, 0)) + 1
        return self.values[key]

    async def sadd(self, key, *members):
        self.values.setdefault(key, set()).update(members)

    async def smembers(self, key):
        return set(self.values.get(key, set()))

    async def srem(self, key, *members):
        self.values.get(key, set()).difference_update(members)

    async def expire(self, key, ex):
        self.ttls[key] = seconds(ex)

    async def ttl(self, key):
        return self.ttls.get(key, -1) if key in self.values else -2

    async def delete(self, *keys):
        for key in keys:
            self.values.pop(key, None)
            self.ttls.pop(key, None)

    def pipeline(self, transaction=True):
        return FakePipeline(self)


@dataclass
class FakePipeline:
    client: FakeRedis
    calls: list = field(default_factory=list)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    def __getattr__(self, name):
        def queue(*args, **kwargs):
            self.calls.append((name, args, kwargs))

        return queue

    async def execute(self):
        for name, args, kwargs in self.calls:
            await getattr(self.client, name)(*args, **kwargs)


def redis_stub() -> Redis:
    """A FakeRedis typed as the client the stores expect."""
    return cast(Redis, FakeRedis())


@dataclass
class SignIn:
    """Stands in for login: finds or creates the user and sets the token cookies."""

    session_factory: async_sessionmaker[AsyncSession]

    async def __call__(
        self, client: AsyncClient, username: str = "alice", name: str = ""
    ) -> User:
        async with UnitOfWork(self.session_factory) as uow, uow.transaction():
            user = await uow.users.get_by_username(username)
            user = user or await uow.users.create(
                username, name or username.title(), f"{username}@example.test"
            )
            await uow.users.mark_login(user, datetime.now(UTC))

        tokens = issue_pair(user.id)
        client.cookies.set(ACCESS_COOKIE, tokens.access_token)
        client.cookies.set(
            REFRESH_COOKIE, tokens.refresh_token, path=REFRESH_COOKIE_PATH
        )
        return user
