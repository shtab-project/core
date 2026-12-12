"""One-time invite links: the user opens one to set a password.

Redis keeps only the token hash, so a Redis leak hands out no live invites.
A new invite replaces the previous one; using it burns it.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from redis.asyncio import Redis

from shtab_core.config import settings
from shtab_core.sessions import redis

INVITE_TTL_SECONDS = 3 * 24 * 3600


def _key(token: str) -> str:
    return "invite:" + hashlib.sha256(token.encode()).hexdigest()


def _owned(user_id: uuid.UUID) -> str:
    """The user's current invite key, to replace it with a newer one."""
    return f"user-invite:{user_id}"


def invite_url(token: str) -> str:
    return f"{settings.public_url}/invite?token={token}"


@dataclass
class InviteStore:
    client: Redis
    ttl: int = INVITE_TTL_SECONDS

    async def create(self, user_id: uuid.UUID) -> str:
        token = secrets.token_urlsafe(32)
        key, owned = _key(token), _owned(user_id)
        previous = await self.client.get(owned)

        async with self.client.pipeline(transaction=True) as pipe:
            if previous:
                pipe.delete(previous)
            pipe.set(key, str(user_id), ex=self.ttl)
            pipe.set(owned, key, ex=self.ttl)
            await pipe.execute()

        return token

    async def consume(self, token: str) -> uuid.UUID | None:
        """Burn the invite and say whose it was; `None` if unknown or expired."""
        stored = await self.client.getdel(_key(token))
        if not stored:
            return None
        user_id = uuid.UUID(stored)  # type: ignore[arg-type]
        await self.client.delete(_owned(user_id))
        return user_id


def get_invites() -> InviteStore:
    return InviteStore(redis)


Invites = Annotated[InviteStore, Depends(get_invites)]
